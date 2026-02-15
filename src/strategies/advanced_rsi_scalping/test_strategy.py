"""
Test script for Advanced RSI Scalping Strategy
Demonstracja użycia strategii z przykładowymi danymi
"""
import sys
import os

# Dodaj ścieżkę do modułu src
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from datetime import datetime, timezone
import random
import numpy as np

from strategies.advanced_rsi_scalping import (
    AdvancedRSIScalpingStrategy,
    ScalpingSettings,
    ExtendedIndicators,
    CandlestickPatternDetector
)
from strategies.advanced_rsi_scalping.settings import TradingMode


def generate_sample_data(n_candles: int = 100, base_price: float = 1.1000,
                         volatility: float = 0.0005, trend: float = 0.0) -> dict:
    """
    Generuj przykładowe dane OHLCV
    
    Args:
        n_candles: Liczba świec
        base_price: Początkowa cena
        volatility: Zmienność (np. 0.0005 = 5 pipsów)
        trend: Trend (-1 do 1, 0 = brak trendu)
    
    Returns:
        Dict z opens, highs, lows, closes, volumes
    """
    opens, highs, lows, closes, volumes = [], [], [], [], []
    
    price = base_price
    for i in range(n_candles):
        # Random walk z trendem
        change = random.gauss(trend * volatility, volatility)
        
        open_price = price
        close_price = price + change
        
        # High i low
        if close_price > open_price:
            high_price = close_price + abs(random.gauss(0, volatility * 0.5))
            low_price = open_price - abs(random.gauss(0, volatility * 0.3))
        else:
            high_price = open_price + abs(random.gauss(0, volatility * 0.3))
            low_price = close_price - abs(random.gauss(0, volatility * 0.5))
        
        volume = random.randint(500, 3000)
        
        opens.append(open_price)
        highs.append(high_price)
        lows.append(low_price)
        closes.append(close_price)
        volumes.append(volume)
        
        price = close_price
    
    return {
        'opens': opens,
        'highs': highs,
        'lows': lows,
        'closes': closes,
        'volumes': volumes
    }


def generate_oversold_scenario(n_candles: int = 100) -> dict:
    """
    Generuj scenariusz z RSI oversold (dla testu sygnału LONG)
    """
    # Start z wyższej ceny, spadaj do oversold
    data = generate_sample_data(n_candles=n_candles, base_price=1.1050, 
                                volatility=0.0008, trend=-0.3)
    
    # Dodaj hammer na końcu
    last_close = data['closes'][-1]
    data['opens'][-1] = last_close + 0.0010
    data['highs'][-1] = data['opens'][-1] + 0.0002
    data['lows'][-1] = last_close - 0.0020
    data['closes'][-1] = data['opens'][-1] - 0.0002
    data['volumes'][-1] = 2500  # Wysoki wolumen
    
    return data


def generate_overbought_scenario(n_candles: int = 100) -> dict:
    """
    Generuj scenariusz z RSI overbought (dla testu sygnału SHORT)
    """
    data = generate_sample_data(n_candles=n_candles, base_price=1.0950,
                                volatility=0.0008, trend=0.3)
    
    # Dodaj shooting star na końcu
    last_close = data['closes'][-1]
    data['opens'][-1] = last_close - 0.0010
    data['highs'][-1] = last_close + 0.0020
    data['lows'][-1] = data['opens'][-1] - 0.0002
    data['closes'][-1] = data['opens'][-1] + 0.0002
    data['volumes'][-1] = 2500
    
    return data


def test_indicators():
    """Test kalkulacji wskaźników"""
    print("\n" + "="*60)
    print("TEST INDICATORS")
    print("="*60)
    
    data = generate_sample_data(100)
    closes = data['closes']
    volumes = data['volumes']
    
    # RSI
    rsi = ExtendedIndicators.calculate_rsi(closes, period=2)
    print(f"\nRSI(2): {rsi:.2f}")
    
    rsi_14 = ExtendedIndicators.calculate_rsi(closes, period=14)
    print(f"RSI(14): {rsi_14:.2f}")
    
    # EMA
    ema_result = ExtendedIndicators.analyze_ema(closes, closes[-1], 8, 21, 50)
    print(f"\nEMA(8): {ema_result.ema_fast:.5f}")
    print(f"EMA(21): {ema_result.ema_slow:.5f}")
    print(f"EMA(50): {ema_result.ema_trend:.5f}" if ema_result.ema_trend else "EMA(50): N/A")
    print(f"Bullish Alignment: {ema_result.bullish_alignment}")
    print(f"Trend Strength: {ema_result.trend_strength:.4f}%")
    
    # MACD
    macd_result = ExtendedIndicators.calculate_macd(closes, 8, 17, 9)
    print(f"\nMACD Line: {macd_result.macd_line:.6f}")
    print(f"Signal Line: {macd_result.signal_line:.6f}")
    print(f"Histogram: {macd_result.histogram:.6f}")
    print(f"Histogram Rising: {macd_result.histogram_rising}")
    print(f"Bullish Crossover: {macd_result.bullish_crossover}")
    
    # Volume
    volume_result = ExtendedIndicators.analyze_volume(volumes, period=20)
    print(f"\nCurrent Volume: {volume_result.current_volume:.0f}")
    print(f"Average Volume: {volume_result.average_volume:.0f}")
    print(f"Volume Ratio: {volume_result.volume_ratio:.2f}x")
    print(f"High Volume: {volume_result.is_high_volume}")


def test_pattern_detection():
    """Test wykrywania wzorców świecowych"""
    print("\n" + "="*60)
    print("TEST CANDLESTICK PATTERN DETECTION")
    print("="*60)
    
    # Test oversold scenario (powinien wykryć bullish patterns)
    data = generate_oversold_scenario()
    patterns = CandlestickPatternDetector.detect_all_patterns(
        data['opens'], data['highs'], data['lows'], data['closes'],
        data['volumes'], direction="bullish"
    )
    
    print("\nBullish patterns in oversold scenario:")
    for p in patterns:
        print(f"  - {p.name}: strength={p.strength.value}, confidence={p.confidence:.2f}")
    
    # Test overbought scenario
    data = generate_overbought_scenario()
    patterns = CandlestickPatternDetector.detect_all_patterns(
        data['opens'], data['highs'], data['lows'], data['closes'],
        data['volumes'], direction="bearish"
    )
    
    print("\nBearish patterns in overbought scenario:")
    for p in patterns:
        print(f"  - {p.name}: strength={p.strength.value}, confidence={p.confidence:.2f}")


def test_full_strategy():
    """Test pełnej strategii"""
    print("\n" + "="*60)
    print("TEST FULL STRATEGY")
    print("="*60)
    
    # Zainicjalizuj strategię
    settings = ScalpingSettings()
    strategy = AdvancedRSIScalpingStrategy(settings)
    
    # Test różnych par
    pairs_to_test = [
        ("EUR/USD", TradingMode.MEAN_REVERSION),
        ("USD/JPY", TradingMode.TREND_FOLLOWING),
        ("GBP/USD", TradingMode.MEAN_REVERSION),
        ("USD/PLN", TradingMode.TREND_FOLLOWING),
    ]
    
    for pair, expected_mode in pairs_to_test:
        mode = settings.get_trading_mode(pair)
        status = "✓" if mode == expected_mode else "✗"
        print(f"{status} {pair}: {mode.value} (expected: {expected_mode.value})")
    
    # Test scenariusza oversold
    print("\n--- Testing LONG signal (oversold scenario) ---")
    data = generate_oversold_scenario()
    
    result = strategy.analyze(
        pair="EUR/USD",
        opens=data['opens'],
        highs=data['highs'],
        lows=data['lows'],
        closes=data['closes'],
        volumes=data['volumes'],
        order_flow_data={
            'delta': 150.0,
            'imbalance_ratio': 0.30,
            'absorption_detected': True,
            'stacked_bids': [1.0950, 1.0945],
            'stacked_asks': []
        }
    )
    
    print(f"\nSignal Valid: {result.valid}")
    print(f"Direction: {result.direction.value if result.direction else 'N/A'}")
    print(f"Total Score: {result.total_score}/{result.min_score_required}")
    print(f"Trading Mode: {result.trading_mode.value}")
    
    if result.valid:
        print(f"\n  Entry: {result.entry_price:.5f}")
        print(f"  Stop Loss: {result.stop_loss:.5f}")
        print(f"  Take Profit: {result.take_profit:.5f}")
        print(f"  R:R Ratio: {result.risk_reward_ratio:.2f}")
        if result.pattern:
            print(f"  Pattern: {result.pattern.name} (confidence: {result.pattern.confidence:.2f})")
    else:
        print(f"\n  Rejection: {result.rejection_reason}")
    
    print("\n  Conditions:")
    for c in result.conditions:
        status = "✓" if c.passed else "✗"
        print(f"    {status} {c.name}: {c.reason} (+{c.score})")


def test_settings():
    """Test konfiguracji"""
    print("\n" + "="*60)
    print("TEST SETTINGS")
    print("="*60)
    
    settings = ScalpingSettings()
    
    print(f"\nRSI Settings:")
    print(f"  Period: {settings.RSI_PERIOD}")
    print(f"  Oversold: {settings.RSI_OVERSOLD}")
    print(f"  Overbought: {settings.RSI_OVERBOUGHT}")
    print(f"  Aggressive: {settings.get_rsi_thresholds(aggressive=True)}")
    
    print(f"\nEMA Settings:")
    print(f"  Fast: {settings.EMA_FAST_PERIOD}")
    print(f"  Slow: {settings.EMA_SLOW_PERIOD}")
    print(f"  Trend: {settings.EMA_TREND_PERIOD}")
    
    print(f"\nMACD Settings:")
    fast, slow, signal = settings.get_macd_settings()
    print(f"  Fast: {fast}, Slow: {slow}, Signal: {signal}")
    print(f"  Use Fast MACD: {settings.USE_FAST_MACD}")
    
    print(f"\nVolume Settings:")
    print(f"  MA Period: {settings.VOLUME_MA_PERIOD}")
    print(f"  High Threshold: {settings.VOLUME_RATIO_THRESHOLD}x")
    print(f"  Very High: {settings.VOLUME_HIGH_THRESHOLD}x")
    
    print(f"\nRisk Management:")
    print(f"  SL Pips: {settings.SL_PIPS_MIN}-{settings.SL_PIPS_MAX}")
    print(f"  TP Pips: {settings.TP_PIPS_MIN}-{settings.TP_PIPS_MAX}")
    print(f"  Min R:R: {settings.TP_RR_MINIMUM}")
    print(f"  Risk per Trade: {settings.RISK_PER_TRADE_PCT}%")
    
    print(f"\nTrend Following Pairs:")
    for pair in settings.TREND_FOLLOWING_PAIRS:
        print(f"  - {pair}")


if __name__ == "__main__":
    print("="*60)
    print("ADVANCED RSI SCALPING STRATEGY - TEST SUITE")
    print("="*60)
    
    test_settings()
    test_indicators()
    test_pattern_detection()
    test_full_strategy()
    
    print("\n" + "="*60)
    print("ALL TESTS COMPLETED")
    print("="*60)
