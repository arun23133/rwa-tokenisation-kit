// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

/// @title AssetRegistry
/// @notice Registry linking tokenised assets to off-chain documentation,
///         valuation history and jurisdiction.
/// @dev UNAUDITED - testnet / educational use only. Records registrar
///      claims; cannot verify real-world ownership or valuation accuracy.
contract AssetRegistry {
    struct Asset {
        string name; string assetType; string jurisdiction;
        uint256 valuationUsdCents; bytes32 documentHash;
        address token; address registrar;
        uint256 registeredAt; uint256 valuationUpdatedAt; bool active;
    }
    struct ValuationPoint { uint256 valuationUsdCents; uint256 recordedAt; address registrar; }

    address public owner;
    address public pendingOwner;
    bool public paused;
    mapping(address => bool) public isRegistrar;
    mapping(bytes32 => Asset) private _assets;
    mapping(bytes32 => ValuationPoint[]) private _valuationHistory;
    bytes32[] public assetIds;

    event AssetRegistered(bytes32 indexed assetId, string name, address token);
    event ValuationUpdated(bytes32 indexed assetId, uint256 valuationUsdCents);
    event DocumentUpdated(bytes32 indexed assetId, bytes32 documentHash);
    event AssetDeactivated(bytes32 indexed assetId);
    event TokenLinked(bytes32 indexed assetId, address token);
    event AssetReactivated(bytes32 indexed assetId);
    event RegistrarUpdated(address indexed registrar, bool allowed);
    event Paused(bool paused);
    event OwnershipTransferred(address indexed previousOwner, address indexed newOwner);

    error NotOwner(); error NotRegistrar(); error AssetExists(); error AssetNotFound();
    error ZeroAddress(); error ContractPaused(); error EmptyName();

    modifier onlyOwner() { if (msg.sender != owner) revert NotOwner(); _; }
    modifier onlyRegistrar() {
        if (!isRegistrar[msg.sender] && msg.sender != owner) revert NotRegistrar(); _;
    }
    modifier whenNotPaused() { if (paused) revert ContractPaused(); _; }

    constructor() { owner = msg.sender; isRegistrar[msg.sender] = true; }

    function setPaused(bool paused_) external onlyOwner { paused = paused_; emit Paused(paused_); }
    function setRegistrar(address registrar, bool allowed) external onlyOwner {
        if (registrar == address(0)) revert ZeroAddress();
        isRegistrar[registrar] = allowed; emit RegistrarUpdated(registrar, allowed);
    }
    function transferOwnership(address newOwner) external onlyOwner {
        if (newOwner == address(0)) revert ZeroAddress(); pendingOwner = newOwner;
    }
    function acceptOwnership() external {
        if (msg.sender != pendingOwner) revert NotOwner();
        emit OwnershipTransferred(owner, pendingOwner);
        owner = pendingOwner; pendingOwner = address(0); isRegistrar[owner] = true;
    }

    function registerAsset(bytes32 assetId, string calldata name_, string calldata assetType,
        string calldata jurisdiction, uint256 valuationUsdCents, bytes32 documentHash, address token)
        external onlyRegistrar whenNotPaused
    {
        if (bytes(name_).length == 0) revert EmptyName();
        if (assetId == bytes32(0)) revert EmptyName();
        if (_assets[assetId].registeredAt != 0) revert AssetExists();
        _assets[assetId] = Asset(name_, assetType, jurisdiction, valuationUsdCents,
            documentHash, token, msg.sender, block.timestamp, block.timestamp, true);
        assetIds.push(assetId);
        _valuationHistory[assetId].push(ValuationPoint(valuationUsdCents, block.timestamp, msg.sender));
        emit AssetRegistered(assetId, name_, token);
    }

    function updateValuation(bytes32 assetId, uint256 valuationUsdCents)
        external onlyRegistrar whenNotPaused
    {
        Asset storage asset = _mustExist(assetId);
        asset.valuationUsdCents = valuationUsdCents;
        asset.valuationUpdatedAt = block.timestamp;
        _valuationHistory[assetId].push(ValuationPoint(valuationUsdCents, block.timestamp, msg.sender));
        emit ValuationUpdated(assetId, valuationUsdCents);
    }
    function updateDocument(bytes32 assetId, bytes32 documentHash) external onlyRegistrar whenNotPaused {
        Asset storage asset = _mustExist(assetId);
        asset.documentHash = documentHash;
        emit DocumentUpdated(assetId, documentHash);
    }
    function linkToken(bytes32 assetId, address token) external onlyRegistrar whenNotPaused {
        if (token == address(0)) revert ZeroAddress();
        Asset storage asset = _mustExist(assetId);
        asset.token = token;
        emit TokenLinked(assetId, token);
    }
    function deactivateAsset(bytes32 assetId) external onlyRegistrar {
        Asset storage asset = _mustExist(assetId);
        asset.active = false; emit AssetDeactivated(assetId);
    }
    function reactivateAsset(bytes32 assetId) external onlyRegistrar whenNotPaused {
        Asset storage asset = _mustExist(assetId);
        asset.active = true; emit AssetReactivated(assetId);
    }

    function getAsset(bytes32 assetId) external view returns (Asset memory) {
        if (_assets[assetId].registeredAt == 0) revert AssetNotFound();
        return _assets[assetId];
    }
    function valuationHistoryCount(bytes32 assetId) external view returns (uint256) {
        return _valuationHistory[assetId].length;
    }
    function valuationHistoryAt(bytes32 assetId, uint256 index)
        external view returns (ValuationPoint memory)
    { return _valuationHistory[assetId][index]; }
    /// @notice Seconds since last valuation; UIs should warn on stale NAV.
    function valuationAgeSeconds(bytes32 assetId) external view returns (uint256) {
        if (_assets[assetId].registeredAt == 0) revert AssetNotFound();
        return block.timestamp - _assets[assetId].valuationUpdatedAt;
    }
    function assetCount() external view returns (uint256) { return assetIds.length; }
    function assetIdsPage(uint256 offset, uint256 limit) external view returns (bytes32[] memory page) {
        uint256 total = assetIds.length;
        if (offset >= total) return new bytes32[](0);
        uint256 end = offset + limit > total ? total : offset + limit;
        page = new bytes32[](end - offset);
        for (uint256 i = offset; i < end; i++) page[i - offset] = assetIds[i];
    }
    function _mustExist(bytes32 assetId) internal view returns (Asset storage asset) {
        asset = _assets[assetId];
        if (asset.registeredAt == 0) revert AssetNotFound();
    }
}
