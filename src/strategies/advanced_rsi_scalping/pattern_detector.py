"""
Candlestick Pattern Detector for Advanced RSI Scalping Strategy
Wykrywanie wzorców świecowych: hammer, engulfing, morning/evening star, etc.
"""
import logging
from typing import List, Dict, Tuple, Optional
from dataclasses import dataclass
from enum import Enum

logger = logging.getLogger(__name__)


class PatternType(Enum):
    """Typ wzorca świecowego"""
    BULLISH = "bullish"
    BEARISH = "bearish"
    NEUTRAL = "neutral"


class PatternStrength(Enum):
    """Siła wzorca"""
    STRONG = "strong"  # Engulfing, Star patterns
    MODERATE = "moderate"  # Hammer, Shooting Star
    WEAK = "weak"  # Doji, Harami


@dataclass
class CandlestickPattern:
    """Wykryty wzorzec świecowy"""
    name: str
    pattern_type: PatternType
    strength: PatternStrength
    confidence: float  # 0.0 - 1.0
    description: str
    candles_used: int  # Ile świec tworzy pattern


@dataclass
class Candle:
    """Pojedyncza świeca"""
    open: float
    high: float
    low: float
    close: float
    volume: float = 0.0
    
    @property
    def body(self) -> float:
        """Rozmiar body (abs)"""
        return abs(self.close - self.open)
    
    @property
    def upper_shadow(self) -> float:
        """Górny knot"""
        return self.high - max(self.open, self.close)
    
    @property
    def lower_shadow(self) -> float:
        """Dolny knot"""
        return min(self.open, self.close) - self.low
    
    @property
    def total_range(self) -> float:
        """Pełny range świecy"""
        return self.high - self.low
    
    @property
    def is_bullish(self) -> bool:
        """Czy świeca bullish (close > open)"""
        return self.close > self.open
    
    @property
    def is_bearish(self) -> bool:
        """Czy świeca bearish (close < open)"""
        return self.close < self.open
    
    @property
    def is_doji(self) -> bool:
        """Czy świeca to doji (małe body)"""
        if self.total_range == 0:
            return True
        return self.body / self.total_range < 0.1
    
    @property
    def body_position(self) -> float:
        """Pozycja body w range (0 = dół, 1 = góra)"""
        if self.total_range == 0:
            return 0.5
        return (min(self.open, self.close) - self.low) / self.total_range


class CandlestickPatternDetector:
    """
    Detektor wzorców świecowych dla strategii scalpingowej
    """
    
    # =========================================================================
    # POMOCNICZE FUNKCJE
    # =========================================================================
    
    @staticmethod
    def create_candles(opens: List[float], highs: List[float], 
                       lows: List[float], closes: List[float],
                       volumes: Optional[List[float]] = None) -> List[Candle]:
        """
        Utwórz listę obiektów Candle z list OHLCV
        """
        if volumes is None:
            volumes = [0.0] * len(opens)
        
        candles = []
        for o, h, l, c, v in zip(opens, highs, lows, closes, volumes):
            candles.append(Candle(open=o, high=h, low=l, close=c, volume=v))
        
        return candles
    
    @staticmethod
    def get_average_body(candles: List[Candle], lookback: int = 10) -> float:
        """Średni rozmiar body z ostatnich N świec"""
        if not candles or len(candles) < lookback:
            lookback = len(candles)
        
        bodies = [c.body for c in candles[-lookback:]]
        return sum(bodies) / len(bodies) if bodies else 0.0
    
    @staticmethod
    def get_average_range(candles: List[Candle], lookback: int = 10) -> float:
        """Średni range z ostatnich N świec"""
        if not candles or len(candles) < lookback:
            lookback = len(candles)
        
        ranges = [c.total_range for c in candles[-lookback:]]
        return sum(ranges) / len(ranges) if ranges else 0.0
    
    # =========================================================================
    # POJEDYNCZE WZORCE (1 świeca)
    # =========================================================================
    
    @staticmethod
    def detect_hammer(candle: Candle, avg_body: float) -> Optional[CandlestickPattern]:
        """
        Hammer (Młotek) - bullish reversal
        - Małe body na górze
        - Długi dolny knot (min 2x body)
        - Mały lub brak górnego knota
        """
        if candle.total_range == 0:
            return None
        
        # Warunki hammera
        body_to_range = candle.body / candle.total_range
        lower_to_body = candle.lower_shadow / candle.body if candle.body > 0 else 0
        upper_shadow_small = candle.upper_shadow < candle.body * 0.5
        
        # Hammer: body na górze, długi dolny knot
        if (body_to_range < 0.3 and  # Małe body
            lower_to_body >= 2.0 and  # Długi dolny knot
            upper_shadow_small and  # Mały górny knot
            candle.body_position > 0.6):  # Body w górnej części
            
            confidence = min(1.0, lower_to_body / 3.0)
            return CandlestickPattern(
                name="hammer",
                pattern_type=PatternType.BULLISH,
                strength=PatternStrength.MODERATE,
                confidence=confidence,
                description="Hammer - potential bullish reversal",
                candles_used=1
            )
        
        return None
    
    @staticmethod
    def detect_inverted_hammer(candle: Candle, avg_body: float) -> Optional[CandlestickPattern]:
        """
        Inverted Hammer - bullish reversal (w downtrend)
        - Małe body na dole
        - Długi górny knot (min 2x body)
        - Mały lub brak dolnego knota
        """
        if candle.total_range == 0:
            return None
        
        body_to_range = candle.body / candle.total_range
        upper_to_body = candle.upper_shadow / candle.body if candle.body > 0 else 0
        lower_shadow_small = candle.lower_shadow < candle.body * 0.5
        
        if (body_to_range < 0.3 and
            upper_to_body >= 2.0 and
            lower_shadow_small and
            candle.body_position < 0.4):
            
            confidence = min(1.0, upper_to_body / 3.0)
            return CandlestickPattern(
                name="inverted_hammer",
                pattern_type=PatternType.BULLISH,
                strength=PatternStrength.MODERATE,
                confidence=confidence,
                description="Inverted Hammer - potential bullish reversal",
                candles_used=1
            )
        
        return None
    
    @staticmethod
    def detect_shooting_star(candle: Candle, avg_body: float) -> Optional[CandlestickPattern]:
        """
        Shooting Star - bearish reversal (w uptrend)
        - Małe body na dole
        - Długi górny knot (min 2x body)
        - Mały lub brak dolnego knota
        """
        if candle.total_range == 0:
            return None
        
        body_to_range = candle.body / candle.total_range
        upper_to_body = candle.upper_shadow / candle.body if candle.body > 0 else 0
        lower_shadow_small = candle.lower_shadow < candle.body * 0.5
        
        if (body_to_range < 0.3 and
            upper_to_body >= 2.0 and
            lower_shadow_small and
            candle.body_position < 0.4):
            
            confidence = min(1.0, upper_to_body / 3.0)
            return CandlestickPattern(
                name="shooting_star",
                pattern_type=PatternType.BEARISH,
                strength=PatternStrength.MODERATE,
                confidence=confidence,
                description="Shooting Star - potential bearish reversal",
                candles_used=1
            )
        
        return None
    
    @staticmethod
    def detect_hanging_man(candle: Candle, avg_body: float) -> Optional[CandlestickPattern]:
        """
        Hanging Man - bearish reversal (w uptrend)
        - Identyczny jak hammer, ale pojawia się w uptrend
        - Małe body na górze, długi dolny knot
        """
        if candle.total_range == 0:
            return None
        
        body_to_range = candle.body / candle.total_range
        lower_to_body = candle.lower_shadow / candle.body if candle.body > 0 else 0
        upper_shadow_small = candle.upper_shadow < candle.body * 0.5
        
        if (body_to_range < 0.3 and
            lower_to_body >= 2.0 and
            upper_shadow_small and
            candle.body_position > 0.6):
            
            confidence = min(1.0, lower_to_body / 3.0)
            return CandlestickPattern(
                name="hanging_man",
                pattern_type=PatternType.BEARISH,
                strength=PatternStrength.MODERATE,
                confidence=confidence,
                description="Hanging Man - potential bearish reversal",
                candles_used=1
            )
        
        return None
    
    @staticmethod
    def detect_doji(candle: Candle, avg_body: float) -> Optional[CandlestickPattern]:
        """
        Doji - niezdecydowanie, potencjalny reversal
        - Bardzo małe body (open ≈ close)
        """
        if candle.total_range == 0:
            return None
        
        body_to_range = candle.body / candle.total_range
        
        if body_to_range < 0.1:  # Body < 10% range
            # Sprawdź typ doji
            if candle.lower_shadow > candle.upper_shadow * 2:
                name = "dragonfly_doji"
                pattern_type = PatternType.BULLISH
                desc = "Dragonfly Doji - bullish reversal signal"
            elif candle.upper_shadow > candle.lower_shadow * 2:
                name = "gravestone_doji"
                pattern_type = PatternType.BEARISH
                desc = "Gravestone Doji - bearish reversal signal"
            else:
                name = "doji"
                pattern_type = PatternType.NEUTRAL
                desc = "Doji - indecision, potential reversal"
            
            return CandlestickPattern(
                name=name,
                pattern_type=pattern_type,
                strength=PatternStrength.WEAK,
                confidence=0.6,
                description=desc,
                candles_used=1
            )
        
        return None
    
    # =========================================================================
    # DWUŚWIECOWE WZORCE (2 świece)
    # =========================================================================
    
    @staticmethod
    def detect_bullish_engulfing(candles: List[Candle]) -> Optional[CandlestickPattern]:
        """
        Bullish Engulfing - silny bullish reversal
        - Pierwsza świeca bearish
        - Druga świeca bullish, całkowicie pochłania pierwszą
        """
        if len(candles) < 2:
            return None
        
        prev, curr = candles[-2], candles[-1]
        
        if (prev.is_bearish and  # Poprzednia bearish
            curr.is_bullish and  # Obecna bullish
            curr.open < prev.close and  # Open poniżej poprzedniego close
            curr.close > prev.open):  # Close powyżej poprzedniego open
            
            # Silniejsze engulfing = większa różnica
            engulf_ratio = curr.body / prev.body if prev.body > 0 else 2.0
            confidence = min(1.0, engulf_ratio / 2.0)
            
            return CandlestickPattern(
                name="bullish_engulfing",
                pattern_type=PatternType.BULLISH,
                strength=PatternStrength.STRONG,
                confidence=confidence,
                description="Bullish Engulfing - strong reversal signal",
                candles_used=2
            )
        
        return None
    
    @staticmethod
    def detect_bearish_engulfing(candles: List[Candle]) -> Optional[CandlestickPattern]:
        """
        Bearish Engulfing - silny bearish reversal
        - Pierwsza świeca bullish
        - Druga świeca bearish, całkowicie pochłania pierwszą
        """
        if len(candles) < 2:
            return None
        
        prev, curr = candles[-2], candles[-1]
        
        if (prev.is_bullish and  # Poprzednia bullish
            curr.is_bearish and  # Obecna bearish
            curr.open > prev.close and  # Open powyżej poprzedniego close
            curr.close < prev.open):  # Close poniżej poprzedniego open
            
            engulf_ratio = curr.body / prev.body if prev.body > 0 else 2.0
            confidence = min(1.0, engulf_ratio / 2.0)
            
            return CandlestickPattern(
                name="bearish_engulfing",
                pattern_type=PatternType.BEARISH,
                strength=PatternStrength.STRONG,
                confidence=confidence,
                description="Bearish Engulfing - strong reversal signal",
                candles_used=2
            )
        
        return None
    
    @staticmethod
    def detect_bullish_harami(candles: List[Candle]) -> Optional[CandlestickPattern]:
        """
        Bullish Harami - bullish reversal
        - Pierwsza świeca bearish (duża)
        - Druga świeca bullish (mała), zawarta w pierwszej
        """
        if len(candles) < 2:
            return None
        
        prev, curr = candles[-2], candles[-1]
        
        if (prev.is_bearish and
            curr.is_bullish and
            curr.body < prev.body and  # Mniejsza
            curr.open > prev.close and  # Open wewnątrz
            curr.close < prev.open):  # Close wewnątrz
            
            return CandlestickPattern(
                name="bullish_harami",
                pattern_type=PatternType.BULLISH,
                strength=PatternStrength.WEAK,
                confidence=0.6,
                description="Bullish Harami - potential reversal",
                candles_used=2
            )
        
        return None
    
    @staticmethod
    def detect_bearish_harami(candles: List[Candle]) -> Optional[CandlestickPattern]:
        """
        Bearish Harami - bearish reversal
        - Pierwsza świeca bullish (duża)
        - Druga świeca bearish (mała), zawarta w pierwszej
        """
        if len(candles) < 2:
            return None
        
        prev, curr = candles[-2], candles[-1]
        
        if (prev.is_bullish and
            curr.is_bearish and
            curr.body < prev.body and
            curr.open < prev.close and
            curr.close > prev.open):
            
            return CandlestickPattern(
                name="bearish_harami",
                pattern_type=PatternType.BEARISH,
                strength=PatternStrength.WEAK,
                confidence=0.6,
                description="Bearish Harami - potential reversal",
                candles_used=2
            )
        
        return None
    
    @staticmethod
    def detect_piercing_line(candles: List[Candle]) -> Optional[CandlestickPattern]:
        """
        Piercing Line - bullish reversal
        - Pierwsza świeca bearish
        - Druga otwiera poniżej low i zamyka powyżej środka pierwszej
        """
        if len(candles) < 2:
            return None
        
        prev, curr = candles[-2], candles[-1]
        mid_prev = (prev.open + prev.close) / 2
        
        if (prev.is_bearish and
            curr.is_bullish and
            curr.open < prev.low and  # Otwiera poniżej low
            curr.close > mid_prev and  # Zamyka powyżej środka
            curr.close < prev.open):  # Ale nie powyżej open
            
            return CandlestickPattern(
                name="piercing_line",
                pattern_type=PatternType.BULLISH,
                strength=PatternStrength.MODERATE,
                confidence=0.7,
                description="Piercing Line - bullish reversal",
                candles_used=2
            )
        
        return None
    
    @staticmethod
    def detect_dark_cloud_cover(candles: List[Candle]) -> Optional[CandlestickPattern]:
        """
        Dark Cloud Cover - bearish reversal
        - Pierwsza świeca bullish
        - Druga otwiera powyżej high i zamyka poniżej środka pierwszej
        """
        if len(candles) < 2:
            return None
        
        prev, curr = candles[-2], candles[-1]
        mid_prev = (prev.open + prev.close) / 2
        
        if (prev.is_bullish and
            curr.is_bearish and
            curr.open > prev.high and  # Otwiera powyżej high
            curr.close < mid_prev and  # Zamyka poniżej środka
            curr.close > prev.open):  # Ale nie poniżej open
            
            return CandlestickPattern(
                name="dark_cloud_cover",
                pattern_type=PatternType.BEARISH,
                strength=PatternStrength.MODERATE,
                confidence=0.7,
                description="Dark Cloud Cover - bearish reversal",
                candles_used=2
            )
        
        return None
    
    @staticmethod
    def detect_tweezer_bottom(candles: List[Candle]) -> Optional[CandlestickPattern]:
        """
        Tweezer Bottom - bullish reversal
        - Dwie świece z identycznymi low (w przybliżeniu)
        - Pierwsza bearish, druga bullish
        """
        if len(candles) < 2:
            return None
        
        prev, curr = candles[-2], candles[-1]
        avg_range = (prev.total_range + curr.total_range) / 2
        tolerance = avg_range * 0.05  # 5% tolerancji
        
        if (prev.is_bearish and
            curr.is_bullish and
            abs(prev.low - curr.low) < tolerance):
            
            return CandlestickPattern(
                name="tweezer_bottom",
                pattern_type=PatternType.BULLISH,
                strength=PatternStrength.MODERATE,
                confidence=0.7,
                description="Tweezer Bottom - support confirmation",
                candles_used=2
            )
        
        return None
    
    @staticmethod
    def detect_tweezer_top(candles: List[Candle]) -> Optional[CandlestickPattern]:
        """
        Tweezer Top - bearish reversal
        - Dwie świece z identycznymi high
        - Pierwsza bullish, druga bearish
        """
        if len(candles) < 2:
            return None
        
        prev, curr = candles[-2], candles[-1]
        avg_range = (prev.total_range + curr.total_range) / 2
        tolerance = avg_range * 0.05
        
        if (prev.is_bullish and
            curr.is_bearish and
            abs(prev.high - curr.high) < tolerance):
            
            return CandlestickPattern(
                name="tweezer_top",
                pattern_type=PatternType.BEARISH,
                strength=PatternStrength.MODERATE,
                confidence=0.7,
                description="Tweezer Top - resistance confirmation",
                candles_used=2
            )
        
        return None
    
    # =========================================================================
    # TRÓJŚWIECOWE WZORCE (3 świece)
    # =========================================================================
    
    @staticmethod
    def detect_morning_star(candles: List[Candle]) -> Optional[CandlestickPattern]:
        """
        Morning Star - silny bullish reversal
        - Pierwsza świeca bearish (duża)
        - Druga świeca mała (gap down) - star
        - Trzecia świeca bullish (duża), zamyka powyżej środka pierwszej
        """
        if len(candles) < 3:
            return None
        
        first, star, last = candles[-3], candles[-2], candles[-1]
        mid_first = (first.open + first.close) / 2
        
        if (first.is_bearish and
            first.body > star.body and  # Star mniejsze
            last.is_bullish and
            last.close > mid_first and  # Zamyka powyżej środka pierwszej
            star.high < first.close):  # Gap down (lub blisko)
            
            return CandlestickPattern(
                name="morning_star",
                pattern_type=PatternType.BULLISH,
                strength=PatternStrength.STRONG,
                confidence=0.85,
                description="Morning Star - strong bullish reversal",
                candles_used=3
            )
        
        return None
    
    @staticmethod
    def detect_evening_star(candles: List[Candle]) -> Optional[CandlestickPattern]:
        """
        Evening Star - silny bearish reversal
        - Pierwsza świeca bullish (duża)
        - Druga świeca mała (gap up) - star
        - Trzecia świeca bearish (duża), zamyka poniżej środka pierwszej
        """
        if len(candles) < 3:
            return None
        
        first, star, last = candles[-3], candles[-2], candles[-1]
        mid_first = (first.open + first.close) / 2
        
        if (first.is_bullish and
            first.body > star.body and
            last.is_bearish and
            last.close < mid_first and
            star.low > first.close):  # Gap up
            
            return CandlestickPattern(
                name="evening_star",
                pattern_type=PatternType.BEARISH,
                strength=PatternStrength.STRONG,
                confidence=0.85,
                description="Evening Star - strong bearish reversal",
                candles_used=3
            )
        
        return None
    
    # =========================================================================
    # GŁÓWNA FUNKCJA DETEKCJI
    # =========================================================================
    
    @classmethod
    def detect_all_patterns(cls, opens: List[float], highs: List[float],
                            lows: List[float], closes: List[float],
                            volumes: Optional[List[float]] = None,
                            direction: str = "both") -> List[CandlestickPattern]:
        """
        Wykryj wszystkie wzorce świecowe
        
        Args:
            opens, highs, lows, closes: Dane OHLC
            volumes: Opcjonalnie wolumeny
            direction: 'bullish', 'bearish', lub 'both'
            
        Returns:
            Lista wykrytych wzorców, posortowana po sile
        """
        if len(closes) < 3:
            return []
        
        candles = cls.create_candles(opens, highs, lows, closes, volumes)
        avg_body = cls.get_average_body(candles)
        
        patterns = []
        curr = candles[-1]
        
        # Wzorce jednośwkiecowe
        single_detectors = [
            cls.detect_hammer,
            cls.detect_inverted_hammer,
            cls.detect_shooting_star,
            cls.detect_hanging_man,
            cls.detect_doji,
        ]
        
        for detector in single_detectors:
            pattern = detector(curr, avg_body)
            if pattern:
                patterns.append(pattern)
        
        # Wzorce dwuświecowe
        double_detectors = [
            cls.detect_bullish_engulfing,
            cls.detect_bearish_engulfing,
            cls.detect_bullish_harami,
            cls.detect_bearish_harami,
            cls.detect_piercing_line,
            cls.detect_dark_cloud_cover,
            cls.detect_tweezer_bottom,
            cls.detect_tweezer_top,
        ]
        
        for detector in double_detectors:
            pattern = detector(candles)
            if pattern:
                patterns.append(pattern)
        
        # Wzorce trójświecowe
        triple_detectors = [
            cls.detect_morning_star,
            cls.detect_evening_star,
        ]
        
        for detector in triple_detectors:
            pattern = detector(candles)
            if pattern:
                patterns.append(pattern)
        
        # Filtruj po kierunku
        if direction == "bullish":
            patterns = [p for p in patterns if p.pattern_type == PatternType.BULLISH]
        elif direction == "bearish":
            patterns = [p for p in patterns if p.pattern_type == PatternType.BEARISH]
        
        # Sortuj po sile i confidence
        strength_order = {
            PatternStrength.STRONG: 0,
            PatternStrength.MODERATE: 1,
            PatternStrength.WEAK: 2
        }
        
        patterns.sort(key=lambda p: (strength_order[p.strength], -p.confidence))
        
        return patterns
    
    @classmethod
    def detect_bullish_reversal(cls, opens: List[float], highs: List[float],
                                 lows: List[float], closes: List[float],
                                 volumes: Optional[List[float]] = None) -> Tuple[bool, Optional[CandlestickPattern], str]:
        """
        Sprawdź czy jest bullish reversal pattern
        
        Returns:
            (found, best_pattern, reason)
        """
        patterns = cls.detect_all_patterns(opens, highs, lows, closes, volumes, "bullish")
        
        if not patterns:
            return (False, None, "No bullish reversal pattern detected")
        
        best = patterns[0]
        return (True, best, f"{best.name} detected (strength: {best.strength.value}, confidence: {best.confidence:.2f})")
    
    @classmethod
    def detect_bearish_reversal(cls, opens: List[float], highs: List[float],
                                 lows: List[float], closes: List[float],
                                 volumes: Optional[List[float]] = None) -> Tuple[bool, Optional[CandlestickPattern], str]:
        """
        Sprawdź czy jest bearish reversal pattern
        
        Returns:
            (found, best_pattern, reason)
        """
        patterns = cls.detect_all_patterns(opens, highs, lows, closes, volumes, "bearish")
        
        if not patterns:
            return (False, None, "No bearish reversal pattern detected")
        
        best = patterns[0]
        return (True, best, f"{best.name} detected (strength: {best.strength.value}, confidence: {best.confidence:.2f})")
