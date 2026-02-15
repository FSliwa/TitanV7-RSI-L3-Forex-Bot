"""
Solana Wallet - Connection using Phantom Secret Key
====================================================
Używa secret key wyeksportowanego z Phantom Wallet
do podpisywania transakcji on-chain.
"""

import os
import base58
import logging
from typing import Optional
from solders.keypair import Keypair
from solana.rpc.async_api import AsyncClient
from solana.rpc.commitment import Commitment

logger = logging.getLogger(__name__)


class SolanaWallet:
    """
    Wallet Solana używający secret key z Phantom.
    
    Secret key można wyeksportować z Phantom:
    Settings → Security & Privacy → Export Private Key
    """
    
    def __init__(
        self,
        secret_key: Optional[str] = None,
        rpc_url: Optional[str] = None
    ):
        """
        Args:
            secret_key: Base58-encoded private key z Phantom
            rpc_url: Solana RPC URL (Helius, QuickNode, etc.)
        """
        # Load from env if not provided (compatible with pump-fun-sniper-bot)
        self.secret_key = secret_key or os.getenv("PRIVATE_KEY", "") or os.getenv("PHANTOM_SECRET_KEY", "")
        self.rpc_url = rpc_url or os.getenv("RPC_URL", "") or os.getenv("SOLANA_RPC_URL", "https://api.mainnet-beta.solana.com")
        
        # Validate
        if not self.secret_key:
            raise ValueError("PRIVATE_KEY is required! Export from Phantom: Settings → Security → Export Private Key")
        
        # Initialize keypair
        self.keypair = self._load_keypair()
        self.public_key = self.keypair.pubkey()
        
        # RPC Client
        self.client: Optional[AsyncClient] = None
        
        logger.info(f"🔐 Wallet initialized: {str(self.public_key)[:8]}...{str(self.public_key)[-4:]}")
    
    def _load_keypair(self) -> Keypair:
        """Load keypair from secret key"""
        try:
            # Phantom exports as base58
            secret_bytes = base58.b58decode(self.secret_key)
            return Keypair.from_bytes(secret_bytes)
        except Exception as e:
            logger.error(f"❌ Failed to load keypair: {e}")
            raise ValueError(f"Invalid secret key format: {e}")
    
    async def connect(self) -> bool:
        """Connect to Solana RPC"""
        try:
            self.client = AsyncClient(
                self.rpc_url,
                commitment=Commitment("confirmed")
            )
            
            # Test connection
            version = await self.client.get_version()
            logger.info(f"✅ Connected to Solana RPC (version: {version.value.solana_core})")
            return True
            
        except Exception as e:
            logger.error(f"❌ Failed to connect to RPC: {e}")
            return False
    
    async def disconnect(self):
        """Disconnect from RPC"""
        if self.client:
            await self.client.close()
            logger.info("🔌 Disconnected from Solana RPC")
    
    async def get_sol_balance(self) -> float:
        """Get SOL balance"""
        try:
            if not self.client:
                await self.connect()
            
            response = await self.client.get_balance(self.public_key)
            lamports = response.value
            sol = lamports / 1_000_000_000  # 1 SOL = 1e9 lamports
            return sol
            
        except Exception as e:
            logger.error(f"❌ Failed to get balance: {e}")
            return 0.0
    
    async def get_usdc_balance(self) -> float:
        """Get USDC balance (SPL Token)"""
        try:
            if not self.client:
                await self.connect()
            
            # USDC Mint address on Solana
            USDC_MINT = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"
            
            # Get token accounts
            from solders.pubkey import Pubkey
            from spl.token.instructions import get_associated_token_address
            
            usdc_mint = Pubkey.from_string(USDC_MINT)
            ata = get_associated_token_address(self.public_key, usdc_mint)
            
            response = await self.client.get_token_account_balance(ata)
            if response.value:
                return float(response.value.ui_amount or 0)
            return 0.0
            
        except Exception as e:
            logger.error(f"❌ Failed to get USDC balance: {e}")
            return 0.0
    
    def sign_message(self, message: bytes) -> bytes:
        """Sign a message with the wallet"""
        return self.keypair.sign_message(message)
    
    @property
    def address(self) -> str:
        """Get wallet address as string"""
        return str(self.public_key)
