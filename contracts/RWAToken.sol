// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

/// @title RWAToken
/// @notice ERC-20 style fractional real-world-asset token with compliance
///         controls: KYC whitelist, freeze, pause, per-account lockups,
///         optional supply cap and a separate compliance-officer role.
/// @dev UNAUDITED - testnet / educational use only. Do not deploy with real
///      assets without a security audit and legal advice; tokenised assets
///      are usually regulated securities.
contract RWAToken {
    string public name;
    string public symbol;
    uint8 public constant decimals = 18;
    uint256 public totalSupply;
    uint256 public maxSupply; // 0 = no cap set yet; once set it can only shrink
    address public owner;
    address public complianceOfficer;
    address public pendingOwner;
    bool public paused;

    mapping(address => uint256) public balanceOf;
    mapping(address => mapping(address => uint256)) public allowance;
    mapping(address => bool) public whitelisted;
    mapping(address => bool) public frozen;
    mapping(address => uint64) public lockupUntil; // unix ts; transfers out blocked before

    event Transfer(address indexed from, address indexed to, uint256 value);
    event Approval(address indexed owner_, address indexed spender, uint256 value);
    event WhitelistUpdated(address indexed account, bool allowed);
    event AccountFrozen(address indexed account, bool isFrozen);
    event LockupUpdated(address indexed account, uint64 until);
    event Paused(address indexed account);
    event Unpaused(address indexed account);
    event OwnershipTransferStarted(address indexed current, address indexed pending);
    event OwnershipTransferred(address indexed previousOwner, address indexed newOwner);
    event ComplianceOfficerUpdated(address indexed officer);
    event MaxSupplyUpdated(uint256 maxSupply);
    event ForcedTransfer(address indexed from, address indexed to, uint256 amount, string reason);

    error NotOwner(); error NotCompliance(); error ContractPaused();
    error NotWhitelisted(address account); error AccountIsFrozen(address account);
    error AccountLocked(address account, uint64 until);
    error InsufficientBalance(); error InsufficientAllowance();
    error ZeroAddress(); error ZeroAmount(); error SupplyCapExceeded(); error CapCanOnlyShrink();

    modifier onlyOwner() { if (msg.sender != owner) revert NotOwner(); _; }
    modifier onlyCompliance() {
        if (msg.sender != owner && msg.sender != complianceOfficer) revert NotCompliance(); _;
    }
    modifier whenNotPaused() { if (paused) revert ContractPaused(); _; }

    constructor(string memory name_, string memory symbol_) {
        name = name_; symbol = symbol_; owner = msg.sender; complianceOfficer = msg.sender;
        whitelisted[msg.sender] = true;
        emit WhitelistUpdated(msg.sender, true);
    }

    // ---- compliance administration ----
    function setWhitelisted(address account, bool allowed) external onlyCompliance {
        if (account == address(0)) revert ZeroAddress();
        whitelisted[account] = allowed; emit WhitelistUpdated(account, allowed);
    }
    function setWhitelistedBatch(address[] calldata accounts, bool allowed) external onlyCompliance {
        for (uint256 i = 0; i < accounts.length; i++) {
            if (accounts[i] == address(0)) revert ZeroAddress();
            whitelisted[accounts[i]] = allowed; emit WhitelistUpdated(accounts[i], allowed);
        }
    }
    function setFrozen(address account, bool isFrozen) external onlyCompliance {
        frozen[account] = isFrozen; emit AccountFrozen(account, isFrozen);
    }
    function setLockup(address account, uint64 until) external onlyCompliance {
        lockupUntil[account] = until; emit LockupUpdated(account, until);
    }
    function setComplianceOfficer(address officer) external onlyOwner {
        if (officer == address(0)) revert ZeroAddress();
        complianceOfficer = officer; emit ComplianceOfficerUpdated(officer);
    }
    function setMaxSupply(uint256 cap) external onlyOwner {
        // cap == 0 means "no cap" in storage, so setting 0 would silently
        // REMOVE an existing cap and break the shrink-only guarantee.
        if (cap == 0) revert ZeroAmount();
        if (cap < totalSupply) revert SupplyCapExceeded();
        if (maxSupply != 0 && cap > maxSupply) revert CapCanOnlyShrink();
        maxSupply = cap; emit MaxSupplyUpdated(cap);
    }
    function pause() external onlyCompliance { paused = true; emit Paused(msg.sender); }
    function unpause() external onlyOwner { paused = false; emit Unpaused(msg.sender); }

    /// @notice Two-step ownership transfer (new owner must accept).
    function transferOwnership(address newOwner) external onlyOwner {
        if (newOwner == address(0)) revert ZeroAddress();
        pendingOwner = newOwner; emit OwnershipTransferStarted(owner, newOwner);
    }
    function acceptOwnership() external {
        if (msg.sender != pendingOwner) revert NotOwner();
        emit OwnershipTransferred(owner, pendingOwner);
        owner = pendingOwner; pendingOwner = address(0); whitelisted[owner] = true;
        emit WhitelistUpdated(owner, true);
    }

    /// @notice Court-order / lost-wallet recovery transfer. Bypasses lockup
    ///         and sender whitelist, never recipient checks. Fully logged.
    function forcedTransfer(address from, address to, uint256 amount, string calldata reason)
        external onlyCompliance whenNotPaused
    {
        if (amount == 0) revert ZeroAmount();
        _checkCanHold(to);
        if (balanceOf[from] < amount) revert InsufficientBalance();
        balanceOf[from] -= amount; balanceOf[to] += amount;
        emit Transfer(from, to, amount);
        emit ForcedTransfer(from, to, amount, reason);
    }

    // ---- issuance ----
    function mint(address to, uint256 amount) external onlyOwner whenNotPaused {
        if (amount == 0) revert ZeroAmount();
        if (maxSupply != 0 && totalSupply + amount > maxSupply) revert SupplyCapExceeded();
        _checkCanHold(to);
        totalSupply += amount; balanceOf[to] += amount;
        emit Transfer(address(0), to, amount);
    }
    function burn(uint256 amount) external whenNotPaused {
        if (amount == 0) revert ZeroAmount();
        // A frozen/locked holder must not be able to destroy regulated
        // shares to escape a freeze or lockup.
        if (frozen[msg.sender]) revert AccountIsFrozen(msg.sender);
        if (block.timestamp < lockupUntil[msg.sender]) revert AccountLocked(msg.sender, lockupUntil[msg.sender]);
        if (balanceOf[msg.sender] < amount) revert InsufficientBalance();
        balanceOf[msg.sender] -= amount; totalSupply -= amount;
        emit Transfer(msg.sender, address(0), amount);
    }

    // ---- ERC-20 ----
    function approve(address spender, uint256 amount) external whenNotPaused returns (bool) {
        if (spender == address(0)) revert ZeroAddress();
        allowance[msg.sender][spender] = amount;
        emit Approval(msg.sender, spender, amount); return true;
    }
    function increaseAllowance(address spender, uint256 added) external whenNotPaused returns (bool) {
        if (spender == address(0)) revert ZeroAddress();
        allowance[msg.sender][spender] += added;
        emit Approval(msg.sender, spender, allowance[msg.sender][spender]); return true;
    }
    function decreaseAllowance(address spender, uint256 subtracted) external whenNotPaused returns (bool) {
        uint256 current = allowance[msg.sender][spender];
        if (current < subtracted) revert InsufficientAllowance();
        allowance[msg.sender][spender] = current - subtracted;
        emit Approval(msg.sender, spender, allowance[msg.sender][spender]); return true;
    }
    function transfer(address to, uint256 amount) external whenNotPaused returns (bool) {
        _transfer(msg.sender, to, amount); return true;
    }
    function transferFrom(address from, address to, uint256 amount) external whenNotPaused returns (bool) {
        uint256 allowed = allowance[from][msg.sender];
        if (allowed < amount) revert InsufficientAllowance();
        if (allowed != type(uint256).max) allowance[from][msg.sender] = allowed - amount;
        _transfer(from, to, amount); return true;
    }

    /// @notice Pre-flight compliance check for UIs. Reason codes:
    /// 0 ok, 1 paused, 2 zero amount, 3 sender not whitelisted/frozen/locked,
    /// 4 recipient not whitelisted/frozen, 5 insufficient balance.
    function canTransfer(address from, address to, uint256 amount)
        external view returns (bool ok, uint8 reason)
    {
        if (paused) return (false, 1);
        if (amount == 0) return (false, 2);
        if (!whitelisted[from] || frozen[from] || block.timestamp < lockupUntil[from]) return (false, 3);
        if (to == address(0) || !whitelisted[to] || frozen[to]) return (false, 4);
        if (balanceOf[from] < amount) return (false, 5);
        return (true, 0);
    }

    function _checkCanHold(address account) internal view {
        if (account == address(0)) revert ZeroAddress();
        if (!whitelisted[account]) revert NotWhitelisted(account);
        if (frozen[account]) revert AccountIsFrozen(account);
    }
    function _transfer(address from, address to, uint256 amount) internal {
        if (amount == 0) revert ZeroAmount();
        _checkCanHold(from); _checkCanHold(to);
        if (block.timestamp < lockupUntil[from]) revert AccountLocked(from, lockupUntil[from]);
        if (balanceOf[from] < amount) revert InsufficientBalance();
        balanceOf[from] -= amount; balanceOf[to] += amount;
        emit Transfer(from, to, amount);
    }
}
