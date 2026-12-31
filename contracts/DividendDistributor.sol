// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

interface IDividendToken {
    function balanceOf(address account) external view returns (uint256);
    function totalSupply() external view returns (uint256);
    function transferFrom(address from, address to, uint256 amount) external returns (bool);
    function transfer(address to, uint256 amount) external returns (bool);
}

/// @title DividendDistributor
/// @notice Epoch-based income distribution: issuer deposits a payout token
///         (e.g. a stablecoin), holders claim pro-rata to RWAToken balance.
/// @dev UNAUDITED - testnet only. LIMITATION: claim uses balance at claim
///      time against the supply snapshot at epoch creation, so transferring
///      RWA tokens after an epoch opens moves the claim. Issuers should
///      pause transfers or use short claim windows; a production system
///      needs balance snapshots / merkle claims and an audit.
contract DividendDistributor {
    struct Epoch {
        uint256 totalPayout;
        uint256 supplySnapshot;
        uint256 claimedTotal;
        uint64 claimDeadline;
        bool open;
    }
    address public owner;
    IDividendToken public immutable rwaToken;
    IDividendToken public immutable payoutToken;
    bool public paused;
    Epoch[] public epochs;
    mapping(uint256 => mapping(address => bool)) public hasClaimed;
    uint256 private _lock = 1;

    event EpochCreated(uint256 indexed epochId, uint256 totalPayout, uint64 claimDeadline);
    event Claimed(uint256 indexed epochId, address indexed holder, uint256 amount);
    event UnclaimedReclaimed(uint256 indexed epochId, uint256 amount);
    event Paused(bool paused);

    error NotOwner(); error ContractPaused(); error ZeroAmount(); error ZeroAddress();
    error EpochClosed(); error AlreadyClaimed(); error NothingToClaim();
    error DeadlineNotReached(); error TransferFailed(); error Reentrant(); error EpochNotFound();

    modifier onlyOwner() { if (msg.sender != owner) revert NotOwner(); _; }
    modifier nonReentrant() {
        if (_lock != 1) revert Reentrant(); _lock = 2; _; _lock = 1;
    }

    constructor(address rwaToken_, address payoutToken_) {
        if (rwaToken_ == address(0) || payoutToken_ == address(0)) revert ZeroAddress();
        owner = msg.sender;
        rwaToken = IDividendToken(rwaToken_);
        payoutToken = IDividendToken(payoutToken_);
    }

    function setPaused(bool paused_) external onlyOwner {
        paused = paused_; emit Paused(paused_);
    }

    /// @notice Open an epoch. Caller must approve this contract for `amount`
    ///         of payout token first.
    function createEpoch(uint256 amount, uint64 claimWindowSeconds)
        external onlyOwner nonReentrant returns (uint256 epochId)
    {
        if (paused) revert ContractPaused();
        if (amount == 0) revert ZeroAmount();
        if (claimWindowSeconds == 0) revert ZeroAmount();
        uint256 supply = rwaToken.totalSupply();
        if (supply == 0) revert NothingToClaim();
        // Fee-on-transfer payout tokens would leave the epoch underfunded;
        // require the full amount to actually arrive.
        uint256 balBefore = payoutToken.balanceOf(address(this));
        if (!payoutToken.transferFrom(msg.sender, address(this), amount)) revert TransferFailed();
        if (payoutToken.balanceOf(address(this)) - balBefore != amount) revert TransferFailed();
        epochs.push(Epoch(amount, supply, 0, uint64(block.timestamp) + claimWindowSeconds, true));
        epochId = epochs.length - 1;
        emit EpochCreated(epochId, amount, epochs[epochId].claimDeadline);
    }

    function claimable(uint256 epochId, address holder) public view returns (uint256) {
        if (epochId >= epochs.length) return 0;
        Epoch storage e = epochs[epochId];
        if (!e.open || block.timestamp > e.claimDeadline || hasClaimed[epochId][holder]) return 0;
        return (e.totalPayout * rwaToken.balanceOf(holder)) / e.supplySnapshot;
    }

    function claim(uint256 epochId) external nonReentrant {
        if (paused) revert ContractPaused();
        if (epochId >= epochs.length) revert EpochNotFound();
        Epoch storage e = epochs[epochId];
        if (!e.open || block.timestamp > e.claimDeadline) revert EpochClosed();
        if (hasClaimed[epochId][msg.sender]) revert AlreadyClaimed();
        uint256 amount = claimable(epochId, msg.sender);
        if (amount == 0) revert NothingToClaim();
        hasClaimed[epochId][msg.sender] = true;
        e.claimedTotal += amount;
        if (!payoutToken.transfer(msg.sender, amount)) revert TransferFailed();
        emit Claimed(epochId, msg.sender, amount);
    }

    /// @notice After the deadline, issuer reclaims whatever was not claimed.
    function reclaimUnclaimed(uint256 epochId) external onlyOwner nonReentrant {
        if (epochId >= epochs.length) revert EpochNotFound();
        Epoch storage e = epochs[epochId];
        if (!e.open) revert EpochClosed();
        if (block.timestamp <= e.claimDeadline) revert DeadlineNotReached();
        uint256 amount = e.totalPayout - e.claimedTotal;
        e.open = false; e.claimedTotal = e.totalPayout;
        if (amount > 0 && !payoutToken.transfer(owner, amount)) revert TransferFailed();
        emit UnclaimedReclaimed(epochId, amount);
    }

    function epochCount() external view returns (uint256) { return epochs.length; }
}
