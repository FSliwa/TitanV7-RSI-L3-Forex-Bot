# TITAN V7 - Advanced RSI Scalping Strategy with Jupiter Perps Execution
# Wszystkie warunki muszą być spełnione jednocześnie
# Jupiter Perps: USDC collateral, 500x leverage, 0.1% TP
# Helius RPC dla ultra-low latency
# numpy + numba dla ~10-50x szybszych obliczeń

from .strategy import AdvancedRSIScalpingStrategy, SignalResult, SignalDirection
from .settings import ScalpingSettings, TradingMode
from .indicators_extended import ExtendedIndicators, MACDResult, EMAResult, VolumeResult
from .pattern_detector import CandlestickPatternDetector, CandlestickPattern
from .jupiter_executor import JupiterPerpsExecutor, TradeResult, get_jupiter_executor
from .scalping_bot import RSIScalpingBot, BotConfig

# Import zoptymalizowanych indykatorów (opcjonalnie)
try:
    from .indicators_optimized import (
        OptimizedIndicators,
        OptimizedIndicatorResult,
        calculate_rsi_fast,
        calculate_ema_fast,
        calculate_macd_fast,
        NUMBA_AVAILABLE
    )
    OPTIMIZED_AVAILABLE = True
except ImportError:
    OPTIMIZED_AVAILABLE = False
    NUMBA_AVAILABLE = False

__all__ = [
    # Strategy
    'AdvancedRSIScalpingStrategy',
    'SignalResult',
    'SignalDirection',
    
    # Settings
    'ScalpingSettings',
    'TradingMode',
    
    # Indicators (standard)
    'ExtendedIndicators',
    'MACDResult',
    'EMAResult',
    'VolumeResult',
    
    # Indicators (optimized - numpy/numba)
    'OptimizedIndicators',
    'OptimizedIndicatorResult',
    'calculate_rsi_fast',
    'calculate_ema_fast',
    'calculate_macd_fast',
    'NUMBA_AVAILABLE',
    'OPTIMIZED_AVAILABLE',
    
    # Patterns
    'CandlestickPatternDetector',
    'CandlestickPattern',
    
    # Executor (Jupiter Perps)
    'JupiterPerpsExecutor',
    'TradeResult',
    'get_jupiter_executor',
    
    # Bot
    'RSIScalpingBot',
    'BotConfig',
]
