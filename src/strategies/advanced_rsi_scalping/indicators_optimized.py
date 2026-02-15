"""
Zoptymalizowane indykatory techniczne z numpy i numba
~10-50x szybsze niż czyste Python

Wymaga: pip install numpy numba
"""
import numpy as np
from typing import Tuple, Optional
from dataclasses import dataclass

# Próba importu numba - fallback do czystego numpy jeśli brak
try:
    from numba import jit, prange
    NUMBA_AVAILABLE = True
except ImportError:
    NUMBA_AVAILABLE = False
    # Dummy decorator jeśli brak numba
    def jit(*args, **kwargs):
        def decorator(func):
            return func
        return decorator
    prange = range


@dataclass
class OptimizedIndicatorResult:
    """Wynik obliczeń wskaźników"""
    rsi: float
    rsi_array: np.ndarray
    ema_fast: float
    ema_slow: float
    ema_trend: float
    ema_bullish: bool
    ema_separation_pct: float
    macd_line: float
    macd_signal: float
    macd_histogram: float
    macd_histogram_rising: bool
    volume_ratio: float
    high_volume: bool


# ============================================================================
# RSI - Zoptymalizowane z numba
# ============================================================================

@jit(nopython=True, cache=True, fastmath=True)
def _calculate_rsi_numba(closes: np.ndarray, period: int) -> np.ndarray:
    """
    Ultra-szybki RSI z numba JIT
    
    ~50x szybszy niż czyste Python
    """
    n = len(closes)
    if n < period + 1:
        return np.full(n, 50.0)
    
    rsi = np.full(n, 50.0)
    
    # Oblicz zmiany cen
    deltas = np.zeros(n)
    for i in range(1, n):
        deltas[i] = closes[i] - closes[i-1]
    
    # Inicjalne średnie
    gains = np.zeros(n)
    losses = np.zeros(n)
    
    # Pierwsza średnia (SMA)
    sum_gain = 0.0
    sum_loss = 0.0
    for i in range(1, period + 1):
        if deltas[i] > 0:
            sum_gain += deltas[i]
        else:
            sum_loss += abs(deltas[i])
    
    avg_gain = sum_gain / period
    avg_loss = sum_loss / period
    
    if avg_loss == 0:
        rsi[period] = 100.0
    else:
        rs = avg_gain / avg_loss
        rsi[period] = 100.0 - (100.0 / (1.0 + rs))
    
    gains[period] = avg_gain
    losses[period] = avg_loss
    
    # Wilder's smoothing dla pozostałych
    for i in range(period + 1, n):
        delta = deltas[i]
        
        if delta > 0:
            current_gain = delta
            current_loss = 0.0
        else:
            current_gain = 0.0
            current_loss = abs(delta)
        
        # Wilder's smoothing
        avg_gain = (gains[i-1] * (period - 1) + current_gain) / period
        avg_loss = (losses[i-1] * (period - 1) + current_loss) / period
        
        gains[i] = avg_gain
        losses[i] = avg_loss
        
        if avg_loss == 0:
            rsi[i] = 100.0
        else:
            rs = avg_gain / avg_loss
            rsi[i] = 100.0 - (100.0 / (1.0 + rs))
    
    return rsi


def calculate_rsi_fast(closes: np.ndarray, period: int = 2) -> Tuple[float, np.ndarray]:
    """
    Szybki RSI - wrapper dla numba
    
    Returns:
        (current_rsi, rsi_array)
    """
    if not isinstance(closes, np.ndarray):
        closes = np.array(closes, dtype=np.float64)
    
    rsi_array = _calculate_rsi_numba(closes, period)
    return float(rsi_array[-1]), rsi_array


# ============================================================================
# EMA - Zoptymalizowane z numpy
# ============================================================================

@jit(nopython=True, cache=True, fastmath=True)
def _calculate_ema_numba(data: np.ndarray, period: int) -> np.ndarray:
    """
    Ultra-szybki EMA z numba JIT
    """
    n = len(data)
    if n == 0:
        return np.array([0.0])
    
    ema = np.zeros(n)
    multiplier = 2.0 / (period + 1)
    
    # SMA jako początkowa wartość
    if n >= period:
        ema[period - 1] = np.mean(data[:period])
        
        for i in range(period, n):
            ema[i] = (data[i] - ema[i-1]) * multiplier + ema[i-1]
    else:
        ema[0] = data[0]
        for i in range(1, n):
            ema[i] = (data[i] - ema[i-1]) * multiplier + ema[i-1]
    
    return ema


def calculate_ema_fast(data: np.ndarray, period: int) -> Tuple[float, np.ndarray]:
    """
    Szybki EMA - wrapper dla numba
    
    Returns:
        (current_ema, ema_array)
    """
    if not isinstance(data, np.ndarray):
        data = np.array(data, dtype=np.float64)
    
    ema_array = _calculate_ema_numba(data, period)
    return float(ema_array[-1]), ema_array


# ============================================================================
# MACD - Zoptymalizowane
# ============================================================================

def calculate_macd_fast(closes: np.ndarray, 
                        fast: int = 8, 
                        slow: int = 17, 
                        signal: int = 9) -> Tuple[float, float, float, np.ndarray]:
    """
    Szybki MACD
    
    Returns:
        (macd_line, signal_line, histogram, histogram_array)
    """
    if not isinstance(closes, np.ndarray):
        closes = np.array(closes, dtype=np.float64)
    
    # Oblicz EMA
    _, ema_fast = calculate_ema_fast(closes, fast)
    _, ema_slow = calculate_ema_fast(closes, slow)
    
    # MACD line
    macd_line = ema_fast - ema_slow
    
    # Signal line (EMA of MACD)
    _, signal_line_array = calculate_ema_fast(macd_line, signal)
    
    # Histogram
    histogram = macd_line - signal_line_array
    
    return (
        float(macd_line[-1]),
        float(signal_line_array[-1]),
        float(histogram[-1]),
        histogram
    )


# ============================================================================
# Volume Analysis
# ============================================================================

@jit(nopython=True, cache=True, fastmath=True)
def _calculate_volume_ratio_numba(volumes: np.ndarray, period: int) -> float:
    """
    Szybki volume ratio
    """
    n = len(volumes)
    if n < period:
        return 1.0
    
    # Średnia z ostatnich `period` świec (bez bieżącej)
    avg_volume = np.mean(volumes[-(period+1):-1])
    
    if avg_volume == 0:
        return 1.0
    
    return volumes[-1] / avg_volume


def calculate_volume_ratio_fast(volumes: np.ndarray, period: int = 20) -> Tuple[float, float, bool]:
    """
    Szybka analiza wolumenu
    
    Returns:
        (current_volume, volume_ratio, is_high_volume)
    """
    if not isinstance(volumes, np.ndarray):
        volumes = np.array(volumes, dtype=np.float64)
    
    ratio = _calculate_volume_ratio_numba(volumes, period)
    current = float(volumes[-1])
    is_high = ratio >= 1.5
    
    return current, ratio, is_high


# ============================================================================
# All-in-one Calculator
# ============================================================================

class OptimizedIndicators:
    """
    Zoptymalizowane indykatory techniczne
    
    Używa numpy + numba dla maksymalnej wydajności
    ~10-50x szybsze niż czyste Python
    """
    
    def __init__(self,
                 rsi_period: int = 2,
                 ema_fast: int = 8,
                 ema_slow: int = 21,
                 ema_trend: int = 50,
                 macd_fast: int = 8,
                 macd_slow: int = 17,
                 macd_signal: int = 9,
                 volume_period: int = 20):
        
        self.rsi_period = rsi_period
        self.ema_fast_period = ema_fast
        self.ema_slow_period = ema_slow
        self.ema_trend_period = ema_trend
        self.macd_fast = macd_fast
        self.macd_slow = macd_slow
        self.macd_signal = macd_signal
        self.volume_period = volume_period
        
        # Warmup numba JIT przy pierwszym użyciu
        if NUMBA_AVAILABLE:
            self._warmup()
    
    def _warmup(self):
        """Rozgrzewka numba JIT - kompilacja przy pierwszym użyciu"""
        dummy = np.random.rand(100)
        _calculate_rsi_numba(dummy, 2)
        _calculate_ema_numba(dummy, 8)
        _calculate_volume_ratio_numba(dummy, 20)
    
    def calculate_all(self, 
                      closes: np.ndarray, 
                      volumes: Optional[np.ndarray] = None) -> OptimizedIndicatorResult:
        """
        Oblicz wszystkie indykatory naraz
        
        Args:
            closes: Tablica cen zamknięcia
            volumes: Tablica wolumenów (opcjonalne)
            
        Returns:
            OptimizedIndicatorResult z wszystkimi wartościami
        """
        if not isinstance(closes, np.ndarray):
            closes = np.array(closes, dtype=np.float64)
        
        # RSI
        rsi_current, rsi_array = calculate_rsi_fast(closes, self.rsi_period)
        
        # EMA
        ema_fast, _ = calculate_ema_fast(closes, self.ema_fast_period)
        ema_slow, _ = calculate_ema_fast(closes, self.ema_slow_period)
        ema_trend, _ = calculate_ema_fast(closes, self.ema_trend_period)
        
        # EMA analysis
        ema_bullish = ema_fast > ema_slow
        if ema_slow != 0:
            ema_separation_pct = abs(ema_fast - ema_slow) / ema_slow * 100
        else:
            ema_separation_pct = 0.0
        
        # MACD
        macd_line, macd_signal, macd_hist, hist_array = calculate_macd_fast(
            closes, self.macd_fast, self.macd_slow, self.macd_signal
        )
        
        # MACD histogram rising
        if len(hist_array) >= 2:
            macd_histogram_rising = hist_array[-1] > hist_array[-2]
        else:
            macd_histogram_rising = False
        
        # Volume
        if volumes is not None:
            if not isinstance(volumes, np.ndarray):
                volumes = np.array(volumes, dtype=np.float64)
            _, volume_ratio, high_volume = calculate_volume_ratio_fast(volumes, self.volume_period)
        else:
            volume_ratio = 1.0
            high_volume = False
        
        return OptimizedIndicatorResult(
            rsi=rsi_current,
            rsi_array=rsi_array,
            ema_fast=ema_fast,
            ema_slow=ema_slow,
            ema_trend=ema_trend,
            ema_bullish=ema_bullish,
            ema_separation_pct=ema_separation_pct,
            macd_line=macd_line,
            macd_signal=macd_signal,
            macd_histogram=macd_hist,
            macd_histogram_rising=macd_histogram_rising,
            volume_ratio=volume_ratio,
            high_volume=high_volume
        )


# ============================================================================
# Benchmark
# ============================================================================

def benchmark():
    """Test wydajności"""
    import time
    
    # Generuj dane testowe
    np.random.seed(42)
    closes = 100 + np.cumsum(np.random.randn(10000) * 0.1)
    volumes = np.random.rand(10000) * 1000 + 500
    
    print(f"NUMBA available: {NUMBA_AVAILABLE}")
    print(f"Data size: {len(closes)} candles")
    print("-" * 50)
    
    # Warmup
    calc = OptimizedIndicators()
    _ = calc.calculate_all(closes, volumes)
    
    # Benchmark
    iterations = 1000
    
    start = time.perf_counter()
    for _ in range(iterations):
        result = calc.calculate_all(closes, volumes)
    elapsed = time.perf_counter() - start
    
    print(f"Iterations: {iterations}")
    print(f"Total time: {elapsed*1000:.2f}ms")
    print(f"Per iteration: {elapsed/iterations*1000:.3f}ms")
    print(f"Per second: {iterations/elapsed:.0f} calculations/sec")
    print("-" * 50)
    print(f"RSI: {result.rsi:.2f}")
    print(f"EMA fast: {result.ema_fast:.4f}")
    print(f"MACD: {result.macd_line:.6f}")
    print(f"Volume ratio: {result.volume_ratio:.2f}x")


if __name__ == "__main__":
    benchmark()
