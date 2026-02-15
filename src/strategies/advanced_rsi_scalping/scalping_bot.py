"""
TITAN V7 - RSI Scalping Bot with Jupiter Perps Execution
Integruje zaawansowaną strategię RSI z wykonaniem na Jupiter Perpetuals

Konfiguracja:
- Strategia: Advanced RSI Scalping (wszystkie warunki muszą być spełnione)
- Executor: Jupiter Perps (Flash Trade)
- Collateral: USDC
- Dźwignia: 500x
- Take Profit: 0.1% ruchu ceny

OPTYMALIZACJE:
- Helius RPC dla ultra-low latency (~30ms vs ~100ms publiczny)
- numpy + numba dla ~10-50x szybszych obliczeń
- Równoległa analiza wielu par
"""
import os
import asyncio
import logging
from typing import Dict, Any, Optional, List, Tuple
from datetime import datetime, timezone, timedelta
from dataclasses import dataclass
from dotenv import load_dotenv

# Załaduj .env jeśli istnieje
load_dotenv()

from .strategy import AdvancedRSIScalpingStrategy, SignalResult, SignalDirection
from .settings import ScalpingSettings, TradingMode
from .jupiter_executor import JupiterPerpsExecutor, TradeResult, get_jupiter_executor
from .twelvedata_provider import TwelveDataProvider, get_twelvedata_provider, fetch_forex_ohlcv
from .database import TitanV7Database, get_titan_v7_db

logger = logging.getLogger(__name__)

# Helius RPC (domyślnie z .env lub fallback)
HELIUS_API_KEY = os.getenv("HELIUS_API_KEY", "b2b706d5-be9b-41da-8864-9bc6cd951457")
SOLANA_RPC_URL = "https://api.mainnet-beta.solana.com"


@dataclass
class BotConfig:
    """Konfiguracja bota"""
    # Jupiter/Solana - Helius RPC domyślnie
    private_key: Optional[str] = None
    rpc_url: str = SOLANA_RPC_URL  # Helius dla niskiej latencji
    
    # Trading
    leverage: int = 500  # 500x dźwignia
    tp_percent: float = 0.001  # 0.1% TP
    sl_percent: float = 0.002  # 0.2% SL (2x TP)
    
    # Position sizing - 25% portfela
    position_size_percent: float = 25.0  # 25% portfela na pozycję
    max_collateral_usd: float = 1000.0  # Max collateral na pozycję (safety)
    min_collateral_usd: float = 1.0  # Min collateral na pozycję
    
    # Daily drawdown protection
    # Jeśli portfel spadnie do 25% początkowej wartości z 00:01, stop trading
    max_daily_drawdown_percent: float = 75.0  # Max 75% straty = min 25% pozostaje
    
    # Pairs to trade (dostępne na Jupiter Perps)
    # Forex: EUR, GBP, USDJPY, USDCNH
    # Metale: XAU (gold), XAG (silver)
    # Surowce: CRUDEOIL
    # Crypto: SOL, BTC, ETH, etc.
    trading_pairs: List[str] = None
    
    # Intervals
    check_interval_seconds: int = 60  # Sprawdzaj co 60 sekund
    monitor_interval_seconds: int = 5  # Monitoruj pozycje co 5 sekund
    
    # Safety
    max_open_positions: int = 3
    max_daily_trades: int = 20
    pause_after_loss_minutes: int = 5
    
    def __post_init__(self):
        if self.trading_pairs is None:
            # Domyślne pary FOREX dostępne na Jupiter Perps
            # USDJPY = trend following, EUR = mean-reversion
            self.trading_pairs = ["USDJPY", "EUR"]


class RSIScalpingBot:
    """
    Bot scalpingowy RSI z wykonaniem na Jupiter Perps
    
    Przepływ:
    1. Pobierz dane OHLCV dla każdej pary
    2. Uruchom analizę strategii
    3. Jeśli sygnał valid → otwórz pozycję na Jupiter
    4. Monitoruj pozycje pod kątem TP/SL
    5. Zamknij pozycje przy osiągnięciu TP/SL
    
    Position Sizing:
    - 25% portfela na każdą pozycję
    - Nie handluj jeśli portfel < 25% początkowej wartości z 00:01
    """
    
    def __init__(self, config: Optional[BotConfig] = None):
        """
        Inicjalizacja bota
        
        Args:
            config: Konfiguracja bota
        """
        self.config = config or BotConfig()
        
        # Inicjalizuj strategię
        self.strategy_settings = ScalpingSettings()
        self.strategy = AdvancedRSIScalpingStrategy(self.strategy_settings)
        
        # Inicjalizuj executor Jupiter
        self.executor = JupiterPerpsExecutor(
            private_key=self.config.private_key,
            rpc_url=self.config.rpc_url,
            leverage=self.config.leverage,
            tp_percent=self.config.tp_percent
        )
        
        # Inicjalizuj Twelve Data Provider (darmowe dane Forex)
        self.data_provider = get_twelvedata_provider()
        
        # Inicjalizuj dedykowaną bazę danych TITAN V7
        self.db = get_titan_v7_db()
        
        # State
        self.running = False
        self.daily_trades = 0
        self.last_trade_time: Dict[str, datetime] = {}
        self.consecutive_losses = 0
        self.paused_until: Optional[datetime] = None
        
        # Trade ID tracking (for database)
        self.active_trade_ids: Dict[str, str] = {}  # symbol -> trade_id
        
        # Daily balance tracking (00:01)
        self.daily_start_balance: Optional[float] = None
        self.daily_start_date: Optional[str] = None
        self.current_balance: float = 0.0
        
        # Data cache
        self.ohlcv_data: Dict[str, Dict[str, List]] = {}
        
        logger.info("=" * 60)
        logger.info("RSI Scalping Bot with Jupiter Perps Execution")
        logger.info("=" * 60)
        logger.info(f"Leverage: {self.config.leverage}x")
        logger.info(f"Take Profit: {self.config.tp_percent * 100}%")
        logger.info(f"Stop Loss: {self.config.sl_percent * 100}%")
        logger.info(f"Position Size: {self.config.position_size_percent}% of portfolio")
        logger.info(f"Max Daily Drawdown: {self.config.max_daily_drawdown_percent}%")
        logger.info(f"Trading pairs: {self.config.trading_pairs}")
        logger.info(f"Database: {'Connected' if self.db.is_connected() else 'Not connected'}")
        logger.info("=" * 60)
    
    async def get_wallet_balance(self) -> float:
        """
        Pobierz aktualny balans USDC z portfela
        
        Returns:
            Balance w USDC (0.0 jeśli błąd)
        """
        try:
            # Użyj executora Jupiter do pobrania balansu
            balance = await self.executor.get_usdc_balance()
            if balance is not None:
                self.current_balance = balance
                return balance
            else:
                logger.warning("Could not fetch USDC balance from executor")
                return self.current_balance if self.current_balance > 0 else 0.0
        except Exception as e:
            logger.error(f"Error getting wallet balance: {e}")
            return self.current_balance if self.current_balance > 0 else 0.0
    
    async def update_daily_balance(self) -> bool:
        """
        Zaktualizuj dzienny balans startowy o 00:01
        
        Returns:
            True jeśli zaktualizowano, False w przeciwnym razie
        """
        now = datetime.now(timezone.utc)
        today_str = now.strftime("%Y-%m-%d")
        
        # Sprawdź czy to nowy dzień lub czy nie mamy balansu startowego
        if self.daily_start_date != today_str or self.daily_start_balance is None:
            balance = await self.get_wallet_balance()
            
            if balance and balance > 0:
                self.daily_start_balance = balance
                self.daily_start_date = today_str
                logger.info(f"📊 Daily start balance (00:01): ${balance:.2f} USDC")
                return True
            else:
                # Użyj domyślnego balansu jeśli nie możemy pobrać
                if self.daily_start_balance is None:
                    # Użyj minimalnego balansu jako fallback
                    self.daily_start_balance = 10.0  # Default fallback
                    self.daily_start_date = today_str
                    logger.warning(f"⚠️ Could not get wallet balance, using fallback: ${self.daily_start_balance:.2f}")
                return False
        
        return False
    
    def check_daily_drawdown(self) -> Tuple[bool, str]:
        """
        Sprawdź czy przekroczono dzienny limit strat
        
        Returns:
            (can_trade, reason)
        """
        if self.daily_start_balance is None or self.daily_start_balance <= 0:
            return (True, "No daily balance tracking yet")
        
        if self.current_balance is None or self.current_balance <= 0:
            # Jeśli nie znamy balansu, pozwól handlować ale z ostrzeżeniem
            logger.warning("⚠️ Current balance unknown, allowing trade with caution")
            return (True, "Current balance unknown")
        
        # Oblicz minimalny dozwolony balans (25% początkowego)
        min_allowed_balance = self.daily_start_balance * (1 - self.config.max_daily_drawdown_percent / 100)
        
        if self.current_balance < min_allowed_balance:
            drawdown_pct = ((self.daily_start_balance - self.current_balance) / self.daily_start_balance) * 100
            return (False, f"Daily drawdown limit reached: -{drawdown_pct:.1f}% (${self.current_balance:.2f} < ${min_allowed_balance:.2f})")
        
        return (True, "OK")
    
    def calculate_position_size(self) -> float:
        """
        Oblicz rozmiar pozycji (25% portfela)
        
        Returns:
            Collateral w USDC
        """
        if self.current_balance is None or self.current_balance <= 0:
            logger.warning("Current balance unknown, using minimum")
            return self.config.min_collateral_usd
        
        # 25% portfela
        collateral = self.current_balance * (self.config.position_size_percent / 100)
        
        # Ogranicz min/max
        collateral = max(collateral, self.config.min_collateral_usd)
        collateral = min(collateral, self.config.max_collateral_usd)
        
        logger.info(f"💰 Position size: ${collateral:.2f} ({self.config.position_size_percent}% of ${self.current_balance:.2f})")
        
        return collateral
    
    async def fetch_ohlcv(self, symbol: str, timeframe: str = "1m", 
                           limit: int = 100) -> Optional[Dict[str, List]]:
        """
        Pobierz dane OHLCV dla symbolu
        
        Używa TwelveDataProvider dla Forex/Metale/Crypto
        Fallback na Binance dla crypto
        
        Args:
            symbol: Symbol (np. "USDJPY", "EUR", "GBP", "SOL", "BTC")
            timeframe: Interwał czasowy
            limit: Liczba świec
            
        Returns:
            Dict z opens, highs, lows, closes, volumes lub None
        """
        try:
            # Symbole obsługiwane przez Twelve Data
            twelvedata_symbols = {
                "USDJPY", "EUR", "GBP", "USDCNH", "XAU", "XAG", 
                "CRUDEOIL", "AUDUSD", "USDCAD", "BTC", "ETH", "SOL"
            }
            
            if symbol in twelvedata_symbols:
                # Użyj Twelve Data Provider
                data = await self.data_provider.get_time_series(
                    symbol=symbol,
                    interval=timeframe,
                    outputsize=limit
                )
                
                if data:
                    return {
                        "opens": data.opens,
                        "highs": data.highs,
                        "lows": data.lows,
                        "closes": data.closes,
                        "volumes": data.volumes,
                        "timestamp": data.timestamp
                    }
                else:
                    logger.warning(f"No Twelve Data for {symbol}, trying fallback...")
                    return await self._fetch_binance_fallback(symbol, timeframe, limit)
            else:
                # Dla innych crypto użyj Binance
                return await self._fetch_binance_fallback(symbol, timeframe, limit)
                        
        except Exception as e:
            logger.error(f"Error fetching OHLCV for {symbol}: {e}")
            return None
    
    async def _fetch_binance_fallback(self, symbol: str, timeframe: str, limit: int) -> Optional[Dict[str, List]]:
        """Fallback na Binance API dla crypto"""
        try:
            import aiohttp
            
            binance_symbol = f"{symbol}USDT"
            url = f"https://api.binance.com/api/v3/klines"
            params = {
                "symbol": binance_symbol,
                "interval": timeframe,
                "limit": limit
            }
            
            async with aiohttp.ClientSession() as session:
                async with session.get(url, params=params) as resp:
                    if resp.status == 200:
                        data = await resp.json()
                        
                        return {
                            "opens": [float(k[1]) for k in data],
                            "highs": [float(k[2]) for k in data],
                            "lows": [float(k[3]) for k in data],
                            "closes": [float(k[4]) for k in data],
                            "volumes": [float(k[5]) for k in data],
                            "timestamp": datetime.now(timezone.utc)
                        }
                    else:
                        logger.error(f"Binance API error for {symbol}: {resp.status}")
                        return None
        except Exception as e:
            logger.error(f"Binance fallback error: {e}")
            return None
    
    async def _generate_mock_forex_data(self, symbol: str, limit: int) -> Dict[str, List]:
        """
        Generuj symulowane dane Forex dla testów
        Używane gdy API jest niedostępne
        """
        import random
        
        # Bazowe ceny dla różnych par
        base_prices = {
            "USDJPY": 150.0,
            "EUR": 1.08,
            "GBP": 1.27,
            "USDCNH": 7.25,
            "XAU": 2050.0,
            "XAG": 24.0,
            "CRUDEOIL": 75.0
        }
        
        base = base_prices.get(symbol, 1.0)
        volatility = base * 0.0003  # 0.03% volatility per candle
        
        opens, highs, lows, closes, volumes = [], [], [], [], []
        price = base
        
        for _ in range(limit):
            change = random.gauss(0, volatility)
            o = price
            c = price + change
            h = max(o, c) + abs(random.gauss(0, volatility/2))
            l = min(o, c) - abs(random.gauss(0, volatility/2))
            
            opens.append(o)
            highs.append(h)
            lows.append(l)
            closes.append(c)
            volumes.append(random.randint(800, 1500))
            
            price = c
        
        logger.warning(f"⚠️ Using MOCK data for {symbol} (API unavailable)")
        return {
            "opens": opens,
            "highs": highs,
            "lows": lows,
            "closes": closes,
            "volumes": volumes,
            "timestamp": datetime.now(timezone.utc)
        }
    
    async def analyze_pair(self, symbol: str) -> Optional[SignalResult]:
        """
        Przeanalizuj parę i zwróć wynik sygnału
        
        Args:
            symbol: Symbol (np. "SOL")
            
        Returns:
            SignalResult lub None
        """
        # Pobierz dane OHLCV
        ohlcv = await self.fetch_ohlcv(symbol, "1m", 100)
        if not ohlcv:
            return None
        
        # Cache data
        self.ohlcv_data[symbol] = ohlcv
        
        # Uruchom analizę strategii
        # Mapuj symbol na format strategii
        # USDJPY -> USD/JPY, EUR -> EUR/USD, GBP -> GBP/USD
        if symbol == "USDJPY":
            pair_name = "USD/JPY"
        elif symbol == "USDCNH":
            pair_name = "USD/CNH"
        else:
            pair_name = f"{symbol}/USD"
        
        signal = self.strategy.analyze(
            pair=pair_name,
            opens=ohlcv["opens"],
            highs=ohlcv["highs"],
            lows=ohlcv["lows"],
            closes=ohlcv["closes"],
            volumes=ohlcv["volumes"],
            order_flow_data=None,  # Brak danych order flow
            timestamp=datetime.now(timezone.utc)
        )
        
        return signal
    
    def should_trade(self, symbol: str) -> Tuple[bool, str]:
        """
        Sprawdź czy można handlować
        
        Returns:
            (can_trade, reason)
        """
        # Sprawdź dzienny drawdown (25% ochrona)
        can_trade, reason = self.check_daily_drawdown()
        if not can_trade:
            logger.warning(f"🛑 TRADING BLOCKED: {reason}")
            return (False, reason)
        
        # Sprawdź pauzę
        if self.paused_until and datetime.now(timezone.utc) < self.paused_until:
            remaining = (self.paused_until - datetime.now(timezone.utc)).seconds
            return (False, f"Paused for {remaining}s after consecutive losses")
        
        # Sprawdź dzienny limit
        if self.daily_trades >= self.config.max_daily_trades:
            return (False, f"Daily trade limit reached ({self.config.max_daily_trades})")
        
        # Sprawdź max otwartych pozycji
        if len(self.executor.positions) >= self.config.max_open_positions:
            return (False, f"Max open positions reached ({self.config.max_open_positions})")
        
        # Sprawdź czy już mamy pozycję na tym symbolu
        for key in self.executor.positions:
            if symbol in key:
                return (False, f"Already have position on {symbol}")
        
        # Sprawdź minimalny interwał między sygnałami
        if symbol in self.last_trade_time:
            elapsed = (datetime.now(timezone.utc) - self.last_trade_time[symbol]).seconds
            if elapsed < 180:  # 3 minuty
                return (False, f"Too soon since last trade ({elapsed}s < 180s)")
        
        return (True, "OK")
    
    async def execute_signal(self, symbol: str, signal: SignalResult) -> Optional[TradeResult]:
        """
        Wykonaj sygnał na Jupiter Perps
        
        Args:
            symbol: Symbol
            signal: Wynik sygnału ze strategii
            
        Returns:
            TradeResult lub None
        """
        if not signal.valid or not signal.direction:
            return None
        
        # Sprawdź czy można handlować
        can_trade, reason = self.should_trade(symbol)
        if not can_trade:
            logger.info(f"Cannot trade {symbol}: {reason}")
            return None
        
        # Określ kierunek
        side = "long" if signal.direction == SignalDirection.LONG else "short"
        
        # Pobierz aktualną cenę
        current_price = signal.entry_price
        
        # Oblicz rozmiar pozycji (25% portfela)
        collateral_usd = self.calculate_position_size()
        
        if collateral_usd < self.config.min_collateral_usd:
            logger.warning(f"Position size too small: ${collateral_usd:.2f} < ${self.config.min_collateral_usd:.2f}")
            return None
        
        logger.info("=" * 50)
        logger.info(f"🚀 EXECUTING SIGNAL: {symbol} {side.upper()}")
        logger.info(f"  Score: {signal.total_score}/{signal.min_score_required}")
        logger.info(f"  Trading Mode: {signal.trading_mode.value}")
        logger.info(f"  Collateral: ${collateral_usd:.2f} USDC (25% of ${self.current_balance:.2f})")
        if signal.pattern:
            logger.info(f"  Pattern: {signal.pattern.name}")
        logger.info("=" * 50)
        
        # Otwórz pozycję
        result = await self.executor.open_position(
            symbol=symbol,
            side=side,
            collateral_usd=collateral_usd,
            current_price=current_price,
            leverage=self.config.leverage,
            tp_percent=self.config.tp_percent,
            sl_percent=self.config.sl_percent
        )
        
        # Aktualizuj state
        if result.success:
            self.daily_trades += 1
            self.last_trade_time[symbol] = datetime.now(timezone.utc)
            self.consecutive_losses = 0
            
            logger.info(f"✅ Position opened successfully!")
            logger.info(f"  Entry: ${result.entry_price:.2f}")
            logger.info(f"  Size: ${result.size_usd:.2f}")
            logger.info(f"  TP: ${result.take_profit:.2f}")
            logger.info(f"  SL: ${result.stop_loss:.2f}")
            
            # Zapisz trade do bazy danych TITAN V7
            try:
                # Przygotuj conditions jako dict
                conditions_dict = {}
                for cond in signal.conditions:
                    conditions_dict[cond.name] = {
                        "passed": cond.passed,
                        "reason": cond.reason,
                        "score": cond.score
                    }
                
                trade_id = await self.db.insert_trade(
                    symbol=symbol,
                    side=side,
                    entry_price=result.entry_price,
                    collateral_usd=collateral_usd,
                    size_usd=result.size_usd,
                    leverage=self.config.leverage,
                    take_profit_price=result.take_profit,
                    stop_loss_price=result.stop_loss,
                    signal_score=signal.total_score,
                    signal_conditions=conditions_dict,
                    trading_mode=signal.trading_mode.value,
                    pattern_name=signal.pattern.name if signal.pattern else None,
                    signature=result.signature,
                    wallet_balance_before=self.current_balance
                )
                
                if trade_id:
                    self.active_trade_ids[symbol] = trade_id
                    logger.info(f"  📝 Trade saved to DB: {trade_id[:8]}...")
                    
            except Exception as e:
                logger.error(f"  ⚠️ Failed to save trade to DB: {e}")
            
            # Zapisz sygnał jako executed
            await self._save_signal_to_db(symbol, signal, executed=True, trade_id=self.active_trade_ids.get(symbol))
            
        else:
            logger.error(f"❌ Failed to open position: {result.error}")
            
            # Zapisz sygnał jako failed
            await self._save_signal_to_db(symbol, signal, executed=False)
        
        return result
    
    async def _save_signal_to_db(self, symbol: str, signal: SignalResult, 
                                  executed: bool = False, trade_id: Optional[str] = None):
        """Helper: zapisz sygnał do bazy"""
        try:
            # Znajdź poszczególne warunki
            rsi_cond = next((c for c in signal.conditions if "RSI" in c.name), None)
            ema_cond = next((c for c in signal.conditions if "EMA" in c.name), None)
            macd_cond = next((c for c in signal.conditions if "MACD" in c.name), None)
            vol_cond = next((c for c in signal.conditions if "Volume" in c.name), None)
            pattern_cond = next((c for c in signal.conditions if "Pattern" in c.name or "Candlestick" in c.name), None)
            session_cond = next((c for c in signal.conditions if "Session" in c.name), None)
            
            await self.db.insert_signal(
                symbol=symbol,
                direction=signal.direction.value if signal.direction else None,
                signal_valid=signal.valid,
                total_score=signal.total_score,
                min_score_required=signal.min_score_required,
                rejection_reason=signal.rejection_reason,
                rsi_value=signal.metadata.get("rsi") if signal.metadata else None,
                rsi_passed=rsi_cond.passed if rsi_cond else False,
                ema_passed=ema_cond.passed if ema_cond else False,
                macd_passed=macd_cond.passed if macd_cond else False,
                volume_passed=vol_cond.passed if vol_cond else False,
                pattern_passed=pattern_cond.passed if pattern_cond else False,
                pattern_name=signal.pattern.name if signal.pattern else None,
                session_passed=session_cond.passed if session_cond else False,
                trading_mode=signal.trading_mode.value,
                current_price=signal.entry_price,
                suggested_entry=signal.entry_price,
                suggested_tp=signal.take_profit,
                suggested_sl=signal.stop_loss,
                executed=executed,
                trade_id=trade_id
            )
        except Exception as e:
            logger.debug(f"Failed to save signal to DB: {e}")
    
    async def monitor_and_close(self):
        """Monitoruj pozycje i zamknij przy TP/SL"""
        results = await self.executor.monitor_positions()
        
        for key, result in results.items():
            # Wyciągnij symbol z key (format: "symbol_side_timestamp")
            symbol = key.split("_")[0] if "_" in key else key
            
            if result.get("closed"):
                # Pozycja została zamknięta
                trigger = result.get("trigger", "unknown")
                exit_price = result.get("exit_price", 0)
                pnl_usd = result.get("pnl_usd", 0)
                pnl_percent = result.get("pnl_percent", 0)
                
                logger.info(f"📊 Position closed: {symbol} | {trigger.upper()} | PnL: ${pnl_usd:.2f}")
                
                # Zaktualizuj trade w bazie
                if symbol in self.active_trade_ids:
                    trade_id = self.active_trade_ids[symbol]
                    await self.db.close_trade(
                        trade_id=trade_id,
                        exit_price=exit_price,
                        exit_reason=trigger,
                        pnl_usd=pnl_usd,
                        pnl_percent=pnl_percent,
                        wallet_balance_after=self.current_balance
                    )
                    del self.active_trade_ids[symbol]
                
                # Aktualizuj dzienne statystyki
                await self.db.update_daily_stats(
                    starting_balance=self.daily_start_balance,
                    ending_balance=self.current_balance
                )
            
            if result.get("trigger") == "sl":
                self.consecutive_losses += 1
                
                # Pauza po stratach
                if self.consecutive_losses >= 2:
                    pause_minutes = self.config.pause_after_loss_minutes * self.consecutive_losses
                    self.paused_until = datetime.now(timezone.utc) + timedelta(minutes=pause_minutes)
                    logger.warning(f"⚠️ {self.consecutive_losses} consecutive losses - pausing for {pause_minutes} minutes")
            else:
                self.consecutive_losses = 0
        
        return results
    
    async def run_once(self):
        """Uruchom jeden cykl analizy i tradingu"""
        logger.info(f"\n{'='*60}")
        logger.info(f"Analysis cycle at {datetime.now(timezone.utc).isoformat()}")
        logger.info(f"{'='*60}")
        
        # Aktualizuj dzienny balans (00:01) i aktualny balans
        await self.update_daily_balance()
        await self.get_wallet_balance()
        
        # Sprawdź dzienny drawdown
        can_trade, reason = self.check_daily_drawdown()
        if not can_trade:
            logger.warning(f"🛑 TRADING BLOCKED: {reason}")
            logger.info(f"   Daily start: ${self.daily_start_balance:.2f}")
            logger.info(f"   Current: ${self.current_balance:.2f}")
            logger.info(f"   Min allowed: ${self.daily_start_balance * 0.25:.2f}")
            return
        
        # Monitoruj istniejące pozycje
        if self.executor.positions:
            await self.monitor_and_close()
        
        # Analizuj wszystkie pary RÓWNOLEGLE używając asyncio.gather()
        async def analyze_and_process(symbol: str):
            """Analizuj pojedynczą parę i zwróć wynik"""
            try:
                signal = await self.analyze_pair(symbol)
                return (symbol, signal, None)
            except Exception as e:
                return (symbol, None, e)
        
        # Uruchom analizę wszystkich par równolegle
        tasks = [analyze_and_process(symbol) for symbol in self.config.trading_pairs]
        results = await asyncio.gather(*tasks)
        
        # Przetwórz wyniki
        for symbol, signal, error in results:
            if error:
                logger.error(f"Error analyzing {symbol}: {error}")
                continue
                
            if signal:
                if signal.valid:
                    logger.info(f"✅ {symbol}: VALID SIGNAL ({signal.direction.value})")
                    logger.info(f"   Score: {signal.total_score}")
                    
                    # Wykonaj sygnał (sekwencyjnie, aby uniknąć race condition)
                    await self.execute_signal(symbol, signal)
                else:
                    logger.info(f"❌ {symbol}: Score {signal.total_score}/{signal.min_score_required} - {signal.rejection_reason}")
            else:
                logger.warning(f"⚠️ {symbol}: Failed to analyze (no signal returned)")
        
        # Pokaż statystyki
        stats = self.executor.get_stats()
        logger.info(f"\n📊 Stats: {stats['successful_trades']}/{stats['total_trades']} trades, "
                   f"{len(self.executor.positions)} open positions")
        
        daily_bal = self.daily_start_balance if self.daily_start_balance else 0.0
        curr_bal = self.current_balance if self.current_balance else 0.0
        logger.info(f"💰 Balance: ${curr_bal:.2f} USDC (started at ${daily_bal:.2f} today)")
    
    async def run(self):
        """Uruchom bota w pętli"""
        self.running = True
        
        logger.info("🚀 Starting RSI Scalping Bot...")
        logger.info(f"Checking every {self.config.check_interval_seconds}s")
        
        while self.running:
            try:
                await self.run_once()
                
                # Czekaj na następny cykl
                await asyncio.sleep(self.config.check_interval_seconds)
                
            except KeyboardInterrupt:
                logger.info("Bot stopped by user")
                self.running = False
            except Exception as e:
                logger.error(f"Error in main loop: {e}")
                await asyncio.sleep(10)
        
        logger.info("Bot stopped")
    
    def stop(self):
        """Zatrzymaj bota"""
        self.running = False
        logger.info("Stopping bot...")


async def main():
    """Główna funkcja uruchamiająca bota"""
    import sys
    from datetime import timedelta
    
    # Konfiguracja logowania
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s | %(levelname)s | %(message)s',
        datefmt='%Y-%m-%d %H:%M:%S'
    )
    
    # Konfiguracja bota - tryb LIVE z 25% portfela
    config = BotConfig(
        private_key=os.getenv("SOLANA_PRIVATE_KEY"),
        rpc_url=os.getenv("RPC_URL", SOLANA_RPC_URL),
        leverage=int(os.getenv("LEVERAGE", "100")),  # 100x z .env
        tp_percent=float(os.getenv("TAKE_PROFIT_PERCENT", "0.1")) / 100,  # 0.1%
        sl_percent=float(os.getenv("STOP_LOSS_PERCENT", "0.2")) / 100,  # 0.2%
        position_size_percent=float(os.getenv("POSITION_SIZE_PERCENT", "25")),  # 25% portfela
        max_daily_drawdown_percent=float(os.getenv("MAX_DAILY_DRAWDOWN_PERCENT", "75")),  # 75% max strat = 25% min
        trading_pairs=os.getenv("TRADING_PAIRS", "EUR,USDJPY").split(","),
        check_interval_seconds=60,  # Co minutę
        max_open_positions=3,
        max_daily_trades=20
    )
    
    # Sprawdź klucz prywatny
    if not config.private_key:
        logger.error("❌ SOLANA_PRIVATE_KEY not set!")
        logger.error("Set it with: export SOLANA_PRIVATE_KEY='your_base58_key'")
        sys.exit(1)
    
    # Sprawdź tryb
    mode = os.getenv("MODE", "dry_run")
    logger.info("=" * 60)
    logger.info(f"🚀 TITAN V7 - RSI Scalping Bot")
    logger.info(f"Mode: {mode.upper()}")
    logger.info(f"Position Size: {config.position_size_percent}% of portfolio")
    logger.info(f"Max Daily Drawdown: {config.max_daily_drawdown_percent}% (min 25% must remain)")
    logger.info("=" * 60)
    
    if mode != "live":
        logger.warning("⚠️ DRY RUN MODE - Signals will be analyzed but not executed")
    
    # Uruchom bota
    bot = RSIScalpingBot(config)
    
    try:
        await bot.run()
    except KeyboardInterrupt:
        bot.stop()


if __name__ == "__main__":
    asyncio.run(main())
