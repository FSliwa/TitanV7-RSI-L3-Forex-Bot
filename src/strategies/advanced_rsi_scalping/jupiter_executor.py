"""
Jupiter Perpetuals Executor for Advanced RSI Scalping Strategy
Wykonuje transakcje na Jupiter Perps (Flash Trade) z USDC jako collateral

Konfiguracja:
- Collateral: USDC
- Dźwignia: 500x
- Take Profit: 0.1% ruchu ceny
- Stop Loss: dynamiczny na podstawie strategii
"""
import os
import json
import asyncio
import subprocess
import logging
from typing import Dict, Any, Optional, Tuple
from datetime import datetime, timezone
from dataclasses import dataclass
from enum import Enum
from pathlib import Path

logger = logging.getLogger(__name__)


class OrderStatus(Enum):
    """Status zlecenia"""
    PENDING = "pending"
    FILLED = "filled"
    CANCELLED = "cancelled"
    FAILED = "failed"


@dataclass
class JupiterPosition:
    """Pozycja na Jupiter Perps"""
    symbol: str
    side: str  # "long" or "short"
    size_usd: float
    collateral_usd: float
    entry_price: float
    leverage: float
    take_profit: float
    stop_loss: float
    opened_at: datetime
    signature: str
    status: str = "open"


@dataclass
class TradeResult:
    """Wynik transakcji"""
    success: bool
    signature: Optional[str]
    entry_price: Optional[float]
    size_usd: Optional[float]
    collateral_usd: Optional[float]
    leverage: float
    take_profit: Optional[float]
    stop_loss: Optional[float]
    error: Optional[str]
    timing: Optional[Dict[str, int]]


class JupiterPerpsExecutor:
    """
    Executor transakcji na Jupiter Perpetuals (Flash Trade)
    
    Używa flash-sdk przez Node.js subprocess
    """
    
    # Stałe konfiguracyjne
    DEFAULT_LEVERAGE = 500  # 500x dźwignia
    TP_PERCENT = 0.001  # 0.1% Take Profit
    COLLATERAL_TOKEN = "USDC"
    
    # Mapowanie symboli na Jupiter Perps
    SYMBOL_MAP = {
        # Forex pairs (FX)
        "USD/JPY": "USDJPY",
        "USDJPY": "USDJPY",
        "EUR/USD": "EUR",
        "EURUSD": "EUR",
        "EUR": "EUR",
        "GBP/USD": "GBP",
        "GBPUSD": "GBP",
        "GBP": "GBP",
        "USD/CNH": "USDCNH",
        "USDCNH": "USDCNH",
        
        # Metals
        "XAU/USD": "XAU",
        "XAUUSD": "XAU",
        "XAU": "XAU",
        "GOLD": "XAU",
        "XAG/USD": "XAG",
        "XAGUSD": "XAG",
        "XAG": "XAG",
        "SILVER": "XAG",
        
        # Commodities
        "CRUDEOIL": "CRUDEOIL",
        "OIL": "CRUDEOIL",
        
        # Crypto pairs
        "BTC/USD": "BTC",
        "BTCUSD": "BTC",
        "BTC": "BTC",
        "ETH/USD": "ETH",
        "ETHUSD": "ETH",
        "ETH": "ETH",
        "SOL/USD": "SOL",
        "SOLUSD": "SOL",
        "SOL": "SOL",
    }
    
    # Dostępne pary na Jupiter Perps
    SUPPORTED_SYMBOLS = [
        # Forex
        "USDJPY", "EUR", "GBP", "USDCNH",
        # Metals
        "XAU", "XAG",
        # Commodities
        "CRUDEOIL",
        # Crypto
        "SOL", "BTC", "ETH", "JitoSOL", "ZEC", "BNB", "JUP", "PYTH", "JTO", "RAY"
    ]
    
    def __init__(self, 
                 private_key: Optional[str] = None,
                 rpc_url: Optional[str] = None,
                 flash_client_path: Optional[str] = None,
                 leverage: int = DEFAULT_LEVERAGE,
                 tp_percent: float = TP_PERCENT):
        """
        Inicjalizacja executora
        
        Args:
            private_key: Klucz prywatny Solana (base58)
            rpc_url: URL RPC Solana
            flash_client_path: Ścieżka do flash_client.js
            leverage: Dźwignia (domyślnie 500x)
            tp_percent: Take Profit jako % (domyślnie 0.1% = 0.001)
        """
        self.private_key = private_key or os.getenv("SOLANA_PRIVATE_KEY")
        self.rpc_url = rpc_url or os.getenv("RPC_URL", "https://api.mainnet-beta.solana.com")
        
        # Znajdź ścieżkę do flash_client.js
        if flash_client_path:
            self.flash_client_path = Path(flash_client_path)
        else:
            # Szukaj w różnych lokalizacjach
            possible_paths = [
                Path(__file__).parent / "flash_client.js",
                Path(__file__).parent.parent.parent.parent / "executor" / "flash_bridge" / "flash_client.js",
                Path("/Users/filipsliwa/Desktop/ASE BOT/fixes/server_files/flash_client.js"),
                Path("/Users/filipsliwa/Desktop/ASE BOT/RSI_L3_Orderbook_Bot/src/executor/flash_bridge/flash_client.js"),
            ]
            
            self.flash_client_path = None
            for path in possible_paths:
                if path.exists():
                    self.flash_client_path = path
                    break
            
            if not self.flash_client_path:
                logger.warning("flash_client.js not found in any known location")
        
        self.leverage = leverage
        self.tp_percent = tp_percent
        
        # Aktywne pozycje
        self.positions: Dict[str, JupiterPosition] = {}
        
        # Stats
        self.total_trades = 0
        self.successful_trades = 0
        self.failed_trades = 0
        
        logger.info(f"JupiterPerpsExecutor initialized")
        logger.info(f"  Leverage: {self.leverage}x")
        logger.info(f"  TP: {self.tp_percent * 100}%")
        logger.info(f"  Collateral: {self.COLLATERAL_TOKEN}")
        logger.info(f"  Flash client: {self.flash_client_path}")
    
    def _normalize_symbol(self, symbol: str) -> Optional[str]:
        """
        Normalizuj symbol do formatu Jupiter
        
        Args:
            symbol: Symbol pary (np. "BTC/USD", "BTCUSD", "BTC")
            
        Returns:
            Symbol Jupiter (np. "BTC") lub None
        """
        normalized = symbol.upper().replace("/", "").replace("_", "")
        
        # Sprawdź mapowanie
        if symbol in self.SYMBOL_MAP:
            return self.SYMBOL_MAP[symbol]
        if normalized in self.SYMBOL_MAP:
            return self.SYMBOL_MAP[normalized]
        
        # Spróbuj ekstrakcji bazowej waluty
        for base in self.SUPPORTED_SYMBOLS:
            if base in normalized:
                return base
        
        logger.warning(f"Symbol {symbol} not supported on Jupiter Perps")
        return None
    
    def calculate_take_profit(self, entry_price: float, side: str, 
                               tp_percent: Optional[float] = None) -> float:
        """
        Oblicz cenę Take Profit
        
        Args:
            entry_price: Cena wejścia
            side: "long" lub "short"
            tp_percent: Procent TP (domyślnie self.tp_percent)
            
        Returns:
            Cena TP
        """
        tp_pct = tp_percent or self.tp_percent
        
        if side.lower() == "long":
            return entry_price * (1 + tp_pct)
        else:
            return entry_price * (1 - tp_pct)
    
    def calculate_stop_loss(self, entry_price: float, side: str,
                            sl_percent: float = 0.002) -> float:
        """
        Oblicz cenę Stop Loss (domyślnie 0.2% = 2x TP)
        
        Args:
            entry_price: Cena wejścia
            side: "long" lub "short"
            sl_percent: Procent SL
            
        Returns:
            Cena SL
        """
        if side.lower() == "long":
            return entry_price * (1 - sl_percent)
        else:
            return entry_price * (1 + sl_percent)
    
    async def _call_flash_client(self, command: str, params: Dict[str, Any]) -> Dict[str, Any]:
        """
        Wywołaj flash_client.js przez subprocess
        
        Args:
            command: Komenda (openPosition, closePosition, getPosition, etc.)
            params: Parametry
            
        Returns:
            Wynik jako dict
        """
        if not self.flash_client_path or not self.flash_client_path.exists():
            return {"success": False, "error": "flash_client.js not found"}
        
        if not self.private_key:
            return {"success": False, "error": "No private key configured"}
        
        # Przygotuj input JSON
        input_data = {
            "command": command,
            "privateKey": self.private_key,
            **params
        }
        
        try:
            # Uruchom Node.js
            env = os.environ.copy()
            env["RPC_URL"] = self.rpc_url
            
            process = await asyncio.create_subprocess_exec(
                "node", str(self.flash_client_path),
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                env=env,
                cwd=str(self.flash_client_path.parent)
            )
            
            stdout, stderr = await asyncio.wait_for(
                process.communicate(json.dumps(input_data).encode()),
                timeout=60.0
            )
            
            if stderr:
                logger.debug(f"Flash client stderr: {stderr.decode()}")
            
            if stdout:
                result = json.loads(stdout.decode())
                return result
            else:
                return {"success": False, "error": "No output from flash_client.js"}
                
        except asyncio.TimeoutError:
            return {"success": False, "error": "Flash client timeout (60s)"}
        except json.JSONDecodeError as e:
            return {"success": False, "error": f"Invalid JSON response: {e}"}
        except Exception as e:
            return {"success": False, "error": str(e)}
    
    async def get_current_price(self, symbol: str) -> Optional[float]:
        """
        Pobierz aktualną cenę z Jupiter/Pyth
        
        Args:
            symbol: Symbol (np. "SOL", "BTC")
            
        Returns:
            Aktualna cena lub None
        """
        jupiter_symbol = self._normalize_symbol(symbol)
        if not jupiter_symbol:
            return None
        
        result = await self._call_flash_client("getPrice", {"symbol": jupiter_symbol})
        
        if result.get("success") and result.get("price"):
            return float(result["price"])
        
        # Fallback - pobierz z Jupiter API
        try:
            import aiohttp
            
            # Mapowanie na Jupiter price API
            token_ids = {
                "SOL": "So11111111111111111111111111111111111111112",
                "BTC": "3NZ9JMVBmGAqocybic2c7LQCJScmgsAZ6vQqTDzcqmJh",  # wBTC
                "ETH": "7vfCXTUXx5WJV5JADk17DUJ4ksgau7utNKj4b963voxs",  # wETH
            }
            
            token_id = token_ids.get(jupiter_symbol)
            if token_id:
                async with aiohttp.ClientSession() as session:
                    url = f"https://price.jup.ag/v4/price?ids={token_id}"
                    async with session.get(url) as resp:
                        if resp.status == 200:
                            data = await resp.json()
                            if "data" in data and token_id in data["data"]:
                                return float(data["data"][token_id]["price"])
        except Exception as e:
            logger.error(f"Failed to fetch price from Jupiter API: {e}")
        
        return None
    
    async def get_usdc_balance(self) -> Optional[float]:
        """
        Pobierz saldo USDC
        
        Returns:
            Saldo USDC lub None
        """
        # Próba 1: Flash client
        result = await self._call_flash_client("getBalance", {"token": "USDC"})
        
        if result.get("success"):
            return float(result.get("balance", 0))
        
        # Próba 2: Bezpośrednie zapytanie RPC o USDC token account
        try:
            import aiohttp
            import base58
            
            # USDC mint na Solanie
            USDC_MINT = "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v"
            
            # Pobierz public key z private key
            if self.private_key:
                from nacl.signing import SigningKey
                
                # Dekoduj klucz prywatny
                private_key_bytes = base58.b58decode(self.private_key)
                
                # Jeśli to pełny keypair (64 bajty), użyj pierwszych 32
                if len(private_key_bytes) == 64:
                    seed = private_key_bytes[:32]
                else:
                    seed = private_key_bytes
                
                signing_key = SigningKey(seed)
                public_key = base58.b58encode(bytes(signing_key.verify_key)).decode()
                
                logger.debug(f"Checking USDC balance for wallet: {public_key}")
                
                # Zapytanie RPC o token accounts
                async with aiohttp.ClientSession() as session:
                    payload = {
                        "jsonrpc": "2.0",
                        "id": 1,
                        "method": "getTokenAccountsByOwner",
                        "params": [
                            public_key,
                            {"mint": USDC_MINT},
                            {"encoding": "jsonParsed"}
                        ]
                    }
                    
                    async with session.post(self.rpc_url, json=payload) as resp:
                        if resp.status == 200:
                            data = await resp.json()
                            
                            if "result" in data and "value" in data["result"]:
                                accounts = data["result"]["value"]
                                
                                if accounts:
                                    # Pobierz balance z pierwszego konta
                                    account_data = accounts[0]["account"]["data"]["parsed"]["info"]
                                    token_amount = account_data.get("tokenAmount", {})
                                    ui_amount = float(token_amount.get("uiAmount", 0))
                                    logger.info(f"💰 USDC Balance from RPC: ${ui_amount:.2f}")
                                    return ui_amount
                                else:
                                    logger.warning("No USDC token account found")
                                    return 0.0
                            else:
                                logger.warning(f"RPC error: {data.get('error', 'Unknown error')}")
        except ImportError:
            logger.warning("nacl/base58 not installed, cannot fetch balance via RPC")
        except Exception as e:
            logger.error(f"Error fetching USDC balance via RPC: {e}")
        
        return None
    
    async def open_position(self, 
                            symbol: str,
                            side: str,
                            collateral_usd: float,
                            current_price: Optional[float] = None,
                            leverage: Optional[int] = None,
                            tp_percent: Optional[float] = None,
                            sl_percent: Optional[float] = None) -> TradeResult:
        """
        Otwórz pozycję na Jupiter Perps
        
        Args:
            symbol: Symbol (np. "SOL", "BTC/USD")
            side: "long" lub "short"
            collateral_usd: Collateral w USDC
            current_price: Aktualna cena (opcjonalnie, pobrana automatycznie)
            leverage: Dźwignia (domyślnie self.leverage = 500)
            tp_percent: Take Profit % (domyślnie 0.1%)
            sl_percent: Stop Loss % (domyślnie 0.2%)
            
        Returns:
            TradeResult
        """
        self.total_trades += 1
        
        # Normalizuj symbol
        jupiter_symbol = self._normalize_symbol(symbol)
        if not jupiter_symbol:
            self.failed_trades += 1
            return TradeResult(
                success=False,
                signature=None,
                entry_price=None,
                size_usd=None,
                collateral_usd=collateral_usd,
                leverage=leverage or self.leverage,
                take_profit=None,
                stop_loss=None,
                error=f"Symbol {symbol} not supported",
                timing=None
            )
        
        # Użyj domyślnych wartości
        lev = leverage or self.leverage
        tp_pct = tp_percent or self.tp_percent
        sl_pct = sl_percent or 0.002  # 0.2% SL
        
        # Pobierz aktualną cenę jeśli nie podana
        if not current_price:
            current_price = await self.get_current_price(jupiter_symbol)
            if not current_price:
                self.failed_trades += 1
                return TradeResult(
                    success=False,
                    signature=None,
                    entry_price=None,
                    size_usd=None,
                    collateral_usd=collateral_usd,
                    leverage=lev,
                    take_profit=None,
                    stop_loss=None,
                    error="Failed to fetch current price",
                    timing=None
                )
        
        # Oblicz size USD (collateral * leverage)
        size_usd = collateral_usd * lev
        
        # Oblicz TP i SL
        take_profit = self.calculate_take_profit(current_price, side, tp_pct)
        stop_loss = self.calculate_stop_loss(current_price, side, sl_pct)
        
        logger.info(f"Opening {side.upper()} position on {jupiter_symbol}")
        logger.info(f"  Collateral: ${collateral_usd:.2f} USDC")
        logger.info(f"  Size: ${size_usd:.2f} ({lev}x leverage)")
        logger.info(f"  Entry price: ${current_price:.2f}")
        logger.info(f"  Take Profit: ${take_profit:.2f} ({tp_pct*100:.2f}%)")
        logger.info(f"  Stop Loss: ${stop_loss:.2f} ({sl_pct*100:.2f}%)")
        
        # Wywołaj flash_client
        result = await self._call_flash_client("openPosition", {
            "symbol": jupiter_symbol,
            "side": side.lower(),
            "collateralUsd": collateral_usd,
            "leverage": lev,
            "currentPrice": current_price
        })
        
        if result.get("success"):
            self.successful_trades += 1
            
            signature = result.get("signature")
            
            # Zapisz pozycję
            position = JupiterPosition(
                symbol=jupiter_symbol,
                side=side.lower(),
                size_usd=size_usd,
                collateral_usd=collateral_usd,
                entry_price=current_price,
                leverage=lev,
                take_profit=take_profit,
                stop_loss=stop_loss,
                opened_at=datetime.now(timezone.utc),
                signature=signature
            )
            self.positions[f"{jupiter_symbol}_{side.lower()}"] = position
            
            logger.info(f"✅ Position opened successfully!")
            logger.info(f"  Signature: {signature}")
            
            return TradeResult(
                success=True,
                signature=signature,
                entry_price=current_price,
                size_usd=size_usd,
                collateral_usd=collateral_usd,
                leverage=lev,
                take_profit=take_profit,
                stop_loss=stop_loss,
                error=None,
                timing=result.get("timing")
            )
        else:
            self.failed_trades += 1
            error = result.get("error", "Unknown error")
            logger.error(f"❌ Failed to open position: {error}")
            
            return TradeResult(
                success=False,
                signature=result.get("signature"),
                entry_price=current_price,
                size_usd=size_usd,
                collateral_usd=collateral_usd,
                leverage=lev,
                take_profit=take_profit,
                stop_loss=stop_loss,
                error=error,
                timing=result.get("timing")
            )
    
    async def close_position(self, symbol: str, side: str) -> TradeResult:
        """
        Zamknij pozycję
        
        Args:
            symbol: Symbol
            side: "long" lub "short"
            
        Returns:
            TradeResult
        """
        jupiter_symbol = self._normalize_symbol(symbol)
        if not jupiter_symbol:
            return TradeResult(
                success=False,
                signature=None,
                entry_price=None,
                size_usd=None,
                collateral_usd=None,
                leverage=0,
                take_profit=None,
                stop_loss=None,
                error=f"Symbol {symbol} not supported",
                timing=None
            )
        
        logger.info(f"Closing {side.upper()} position on {jupiter_symbol}")
        
        result = await self._call_flash_client("closePosition", {
            "symbol": jupiter_symbol,
            "side": side.lower()
        })
        
        if result.get("success"):
            # Usuń z aktywnych pozycji
            key = f"{jupiter_symbol}_{side.lower()}"
            if key in self.positions:
                del self.positions[key]
            
            logger.info(f"✅ Position closed successfully!")
            logger.info(f"  Signature: {result.get('signature')}")
            
            return TradeResult(
                success=True,
                signature=result.get("signature"),
                entry_price=None,
                size_usd=None,
                collateral_usd=None,
                leverage=0,
                take_profit=None,
                stop_loss=None,
                error=None,
                timing=None
            )
        else:
            error = result.get("error", "Unknown error")
            logger.error(f"❌ Failed to close position: {error}")
            
            return TradeResult(
                success=False,
                signature=result.get("signature"),
                entry_price=None,
                size_usd=None,
                collateral_usd=None,
                leverage=0,
                take_profit=None,
                stop_loss=None,
                error=error,
                timing=None
            )
    
    async def check_tp_sl(self, symbol: str, side: str, current_price: float) -> Optional[str]:
        """
        Sprawdź czy cena osiągnęła TP lub SL
        
        Args:
            symbol: Symbol
            side: "long" lub "short"
            current_price: Aktualna cena
            
        Returns:
            "tp" jeśli osiągnięto TP, "sl" jeśli SL, None jeśli żaden
        """
        jupiter_symbol = self._normalize_symbol(symbol)
        if not jupiter_symbol:
            return None
        
        key = f"{jupiter_symbol}_{side.lower()}"
        if key not in self.positions:
            return None
        
        position = self.positions[key]
        
        if side.lower() == "long":
            if current_price >= position.take_profit:
                return "tp"
            if current_price <= position.stop_loss:
                return "sl"
        else:  # short
            if current_price <= position.take_profit:
                return "tp"
            if current_price >= position.stop_loss:
                return "sl"
        
        return None
    
    async def monitor_positions(self) -> Dict[str, Any]:
        """
        Monitoruj aktywne pozycje i zamknij przy TP/SL
        
        Returns:
            Dict z wynikami monitoringu
        """
        results = {}
        
        for key, position in list(self.positions.items()):
            current_price = await self.get_current_price(position.symbol)
            if not current_price:
                continue
            
            trigger = await self.check_tp_sl(position.symbol, position.side, current_price)
            
            if trigger:
                logger.info(f"{'🎯 TP' if trigger == 'tp' else '🛑 SL'} triggered for {position.symbol} {position.side}")
                
                close_result = await self.close_position(position.symbol, position.side)
                
                # Oblicz PnL
                if position.side == "long":
                    pnl_pct = (current_price - position.entry_price) / position.entry_price
                else:
                    pnl_pct = (position.entry_price - current_price) / position.entry_price
                
                pnl_usd = position.size_usd * pnl_pct
                
                results[key] = {
                    "trigger": trigger,
                    "entry_price": position.entry_price,
                    "exit_price": current_price,
                    "pnl_pct": pnl_pct * 100,
                    "pnl_usd": pnl_usd,
                    "close_success": close_result.success
                }
                
                logger.info(f"  Entry: ${position.entry_price:.2f}")
                logger.info(f"  Exit: ${current_price:.2f}")
                logger.info(f"  PnL: ${pnl_usd:.2f} ({pnl_pct*100:.2f}%)")
        
        return results
    
    def get_stats(self) -> Dict[str, Any]:
        """Zwróć statystyki executora"""
        return {
            "total_trades": self.total_trades,
            "successful_trades": self.successful_trades,
            "failed_trades": self.failed_trades,
            "success_rate": self.successful_trades / self.total_trades if self.total_trades > 0 else 0,
            "active_positions": len(self.positions),
            "leverage": self.leverage,
            "tp_percent": self.tp_percent * 100,
            "collateral_token": self.COLLATERAL_TOKEN
        }


# Singleton dla łatwego dostępu
_executor_instance: Optional[JupiterPerpsExecutor] = None


def get_jupiter_executor(private_key: Optional[str] = None,
                          leverage: int = 500,
                          tp_percent: float = 0.001) -> JupiterPerpsExecutor:
    """
    Pobierz lub utwórz instancję JupiterPerpsExecutor
    
    Args:
        private_key: Klucz prywatny Solana
        leverage: Dźwignia (500x domyślnie)
        tp_percent: Take Profit % (0.1% domyślnie)
        
    Returns:
        JupiterPerpsExecutor instance
    """
    global _executor_instance
    
    if _executor_instance is None:
        _executor_instance = JupiterPerpsExecutor(
            private_key=private_key,
            leverage=leverage,
            tp_percent=tp_percent
        )
    
    return _executor_instance
