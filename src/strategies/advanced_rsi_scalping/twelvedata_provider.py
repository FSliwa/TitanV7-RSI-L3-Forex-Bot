"""
Twelve Data Provider dla TITAN V7
==================================
Profesjonalny data provider dla danych Forex, Crypto, Stocks.

Funkcje:
- Time Series (OHLCV) - 1m, 5m, 15m, 1h, 1d
- Real-time Quotes
- Wskaźniki techniczne (API-side)
- WebSocket streaming (opcjonalnie)

Limity darmowe:
- 800 API calls/day
- 8 API calls/minute

Rejestracja: https://twelvedata.com/register
"""

import os
import asyncio
import aiohttp
import logging
from typing import Dict, Any, Optional, List, Tuple
from datetime import datetime, timezone, timedelta
from dataclasses import dataclass
from functools import lru_cache
import time

logger = logging.getLogger(__name__)


@dataclass
class OHLCVData:
    """Struktura danych OHLCV"""
    symbol: str
    timestamp: datetime
    opens: List[float]
    highs: List[float]
    lows: List[float]
    closes: List[float]
    volumes: List[float]
    
    @property
    def last_close(self) -> float:
        return self.closes[-1] if self.closes else 0.0
    
    @property
    def last_high(self) -> float:
        return self.highs[-1] if self.highs else 0.0
    
    @property
    def last_low(self) -> float:
        return self.lows[-1] if self.lows else 0.0


@dataclass  
class QuoteData:
    """Real-time quote"""
    symbol: str
    price: float
    bid: float
    ask: float
    timestamp: datetime
    change: float
    percent_change: float


class TwelveDataProvider:
    """
    Twelve Data API Provider
    
    Obsługuje:
    - Forex: EUR/USD, GBP/USD, USD/JPY, USD/CNH, etc.
    - Metale: XAU/USD, XAG/USD
    - Crypto: BTC/USD, ETH/USD, SOL/USD
    - Stocks: AAPL, TSLA, etc.
    """
    
    BASE_URL = "https://api.twelvedata.com"
    
    # Mapowanie symboli TITAN V7 → Twelve Data format
    SYMBOL_MAP = {
        # Forex
        "EUR": "EUR/USD",
        "GBP": "GBP/USD", 
        "USDJPY": "USD/JPY",
        "USDCNH": "USD/CNH",
        "AUDUSD": "AUD/USD",
        "USDCAD": "USD/CAD",
        "USDCHF": "USD/CHF",
        "NZDUSD": "NZD/USD",
        
        # Metale
        "XAU": "XAU/USD",
        "XAG": "XAG/USD",
        
        # Surowce
        "CRUDEOIL": "CL",  # Crude Oil Futures
        "BRENT": "BZ",    # Brent Oil
        
        # Crypto
        "BTC": "BTC/USD",
        "ETH": "ETH/USD",
        "SOL": "SOL/USD",
    }
    
    # Interval mapping
    INTERVAL_MAP = {
        "1m": "1min",
        "3m": "3min",
        "5m": "5min",
        "15m": "15min",
        "30m": "30min",
        "1h": "1h",
        "2h": "2h",
        "4h": "4h",
        "1d": "1day",
        "1w": "1week",
    }
    
    def __init__(self, api_key: Optional[str] = None):
        """
        Inicjalizacja providera
        
        Args:
            api_key: Klucz API Twelve Data (lub z env TWELVEDATA_API_KEY)
        """
        self.api_key = api_key or os.getenv("TWELVEDATA_API_KEY", "")
        
        if not self.api_key:
            logger.warning(
                "⚠️ Brak TWELVEDATA_API_KEY! "
                "Zarejestruj się na https://twelvedata.com/register (DARMOWE)"
            )
        
        # Rate limiting
        self._last_request_time = 0.0
        self._request_count = 0
        self._minute_start = time.time()
        
        # Cache
        self._quote_cache: Dict[str, Tuple[QuoteData, float]] = {}
        self._ohlcv_cache: Dict[str, Tuple[OHLCVData, float]] = {}
        
        # Cache TTL
        self.quote_cache_ttl = 5.0  # 5 sekund dla quotes
        self.ohlcv_cache_ttl = 30.0  # 30 sekund dla OHLCV
        
        logger.info(f"✅ TwelveDataProvider initialized (key: {'SET' if self.api_key else 'MISSING'})")
    
    def _map_symbol(self, symbol: str) -> str:
        """Mapuj symbol TITAN → Twelve Data format"""
        return self.SYMBOL_MAP.get(symbol.upper(), symbol)
    
    def _map_interval(self, interval: str) -> str:
        """Mapuj interval na format Twelve Data"""
        return self.INTERVAL_MAP.get(interval, "1min")
    
    async def _rate_limit(self):
        """Rate limiting: max 8 req/min dla darmowego planu"""
        current_time = time.time()
        
        # Reset counter co minutę
        if current_time - self._minute_start > 60:
            self._request_count = 0
            self._minute_start = current_time
        
        # Jeśli za dużo requestów, poczekaj
        if self._request_count >= 7:  # Zostawiamy 1 zapas
            wait_time = 60 - (current_time - self._minute_start)
            if wait_time > 0:
                logger.warning(f"Rate limit - waiting {wait_time:.1f}s")
                await asyncio.sleep(wait_time)
                self._request_count = 0
                self._minute_start = time.time()
        
        # Min 0.5s między requestami
        time_since_last = current_time - self._last_request_time
        if time_since_last < 0.5:
            await asyncio.sleep(0.5 - time_since_last)
        
        self._last_request_time = time.time()
        self._request_count += 1
    
    async def _request(self, endpoint: str, params: Dict[str, Any]) -> Optional[Dict]:
        """Wykonaj request do API"""
        if not self.api_key:
            logger.error("Brak API key - nie można wykonać requestu")
            return None
        
        await self._rate_limit()
        
        params["apikey"] = self.api_key
        url = f"{self.BASE_URL}/{endpoint}"
        
        try:
            timeout = aiohttp.ClientTimeout(total=15)
            async with aiohttp.ClientSession(timeout=timeout) as session:
                async with session.get(url, params=params) as resp:
                    if resp.status == 200:
                        data = await resp.json()
                        
                        # Sprawdź błędy API
                        if "code" in data and data["code"] != 200:
                            error_msg = data.get("message", "Unknown error")
                            logger.error(f"Twelve Data API error: {error_msg}")
                            return None
                        
                        return data
                    else:
                        logger.error(f"HTTP {resp.status} from Twelve Data")
                        return None
                        
        except asyncio.TimeoutError:
            logger.error("Twelve Data request timeout")
            return None
        except Exception as e:
            logger.error(f"Twelve Data request error: {e}")
            return None
    
    async def get_quote(self, symbol: str, use_cache: bool = True) -> Optional[QuoteData]:
        """
        Pobierz real-time quote dla symbolu
        
        Args:
            symbol: Symbol (np. EUR, USDJPY, XAU)
            use_cache: Czy używać cache
            
        Returns:
            QuoteData lub None
        """
        # Sprawdź cache
        if use_cache and symbol in self._quote_cache:
            cached, timestamp = self._quote_cache[symbol]
            if time.time() - timestamp < self.quote_cache_ttl:
                return cached
        
        td_symbol = self._map_symbol(symbol)
        
        data = await self._request("quote", {"symbol": td_symbol})
        
        if data and ("price" in data or "close" in data):
            # API zwraca 'close' dla Forex, 'price' dla niektórych innych
            price = float(data.get("price", data.get("close", 0)))
            quote = QuoteData(
                symbol=symbol,
                price=price,
                bid=float(data.get("bid", price)),
                ask=float(data.get("ask", price)),
                timestamp=datetime.now(timezone.utc),
                change=float(data.get("change", 0)),
                percent_change=float(data.get("percent_change", 0))
            )
            
            # Cache
            self._quote_cache[symbol] = (quote, time.time())
            
            logger.debug(f"Quote {symbol}: {quote.price} (change: {quote.percent_change}%)")
            return quote
        
        return None
    
    async def get_time_series(
        self, 
        symbol: str, 
        interval: str = "1m",
        outputsize: int = 100,
        use_cache: bool = True
    ) -> Optional[OHLCVData]:
        """
        Pobierz dane OHLCV (świece)
        
        Args:
            symbol: Symbol (np. EUR, USDJPY, XAU)
            interval: Interwał (1m, 5m, 15m, 1h, 1d)
            outputsize: Liczba świec (max 5000)
            use_cache: Czy używać cache
            
        Returns:
            OHLCVData lub None
        """
        cache_key = f"{symbol}_{interval}_{outputsize}"
        
        # Sprawdź cache
        if use_cache and cache_key in self._ohlcv_cache:
            cached, timestamp = self._ohlcv_cache[cache_key]
            if time.time() - timestamp < self.ohlcv_cache_ttl:
                return cached
        
        td_symbol = self._map_symbol(symbol)
        td_interval = self._map_interval(interval)
        
        data = await self._request("time_series", {
            "symbol": td_symbol,
            "interval": td_interval,
            "outputsize": outputsize
        })
        
        if data and "values" in data:
            values = data["values"][::-1]  # Odwróć na chronologiczny
            
            ohlcv = OHLCVData(
                symbol=symbol,
                timestamp=datetime.now(timezone.utc),
                opens=[float(v["open"]) for v in values],
                highs=[float(v["high"]) for v in values],
                lows=[float(v["low"]) for v in values],
                closes=[float(v["close"]) for v in values],
                volumes=[float(v.get("volume", 1000)) for v in values]  # Forex może nie mieć volume
            )
            
            # Cache
            self._ohlcv_cache[cache_key] = (ohlcv, time.time())
            
            logger.debug(f"Time series {symbol}: {len(values)} bars, last close: {ohlcv.last_close}")
            return ohlcv
        
        return None
    
    async def get_technical_indicator(
        self,
        symbol: str,
        indicator: str,
        interval: str = "1m",
        **kwargs
    ) -> Optional[List[float]]:
        """
        Pobierz wskaźnik techniczny z API
        
        Args:
            symbol: Symbol
            indicator: Nazwa wskaźnika (rsi, ema, macd, atr, etc.)
            interval: Interwał
            **kwargs: Parametry wskaźnika (time_period, etc.)
            
        Returns:
            Lista wartości wskaźnika
        """
        td_symbol = self._map_symbol(symbol)
        td_interval = self._map_interval(interval)
        
        params = {
            "symbol": td_symbol,
            "interval": td_interval,
            "outputsize": kwargs.get("outputsize", 50)
        }
        
        # Dodaj specyficzne parametry wskaźnika
        if indicator.lower() == "rsi":
            params["time_period"] = kwargs.get("period", 14)
        elif indicator.lower() == "ema":
            params["time_period"] = kwargs.get("period", 20)
        elif indicator.lower() == "macd":
            params["fast_period"] = kwargs.get("fast_period", 12)
            params["slow_period"] = kwargs.get("slow_period", 26)
            params["signal_period"] = kwargs.get("signal_period", 9)
        elif indicator.lower() == "atr":
            params["time_period"] = kwargs.get("period", 14)
        
        data = await self._request(indicator.lower(), params)
        
        if data and "values" in data:
            values = data["values"][::-1]
            
            # Dla MACD zwracamy macd, signal, histogram
            if indicator.lower() == "macd":
                return {
                    "macd": [float(v.get("macd", 0)) for v in values],
                    "signal": [float(v.get("macd_signal", 0)) for v in values],
                    "histogram": [float(v.get("macd_hist", 0)) for v in values]
                }
            
            # Dla pozostałych - pojedyncza wartość
            key = indicator.lower()
            return [float(v.get(key, 0)) for v in values]
        
        return None
    
    async def get_forex_pairs_batch(
        self,
        symbols: List[str],
        interval: str = "1m",
        outputsize: int = 100
    ) -> Dict[str, OHLCVData]:
        """
        Pobierz dane dla wielu par jednocześnie
        
        Args:
            symbols: Lista symboli
            interval: Interwał
            outputsize: Liczba świec
            
        Returns:
            Dict symbol -> OHLCVData
        """
        results = {}
        
        # Wykonuj sekwencyjnie z rate limiting
        for symbol in symbols:
            data = await self.get_time_series(symbol, interval, outputsize)
            if data:
                results[symbol] = data
            
            # Mały delay między requestami
            await asyncio.sleep(0.2)
        
        return results
    
    def clear_cache(self):
        """Wyczyść cache"""
        self._quote_cache.clear()
        self._ohlcv_cache.clear()
        logger.info("Cache cleared")
    
    async def health_check(self) -> bool:
        """Sprawdź czy API działa"""
        try:
            quote = await self.get_quote("EUR", use_cache=False)
            return quote is not None
        except Exception as e:
            logger.error(f"Health check failed: {e}")
            return False


# Singleton provider
_provider: Optional[TwelveDataProvider] = None


def get_twelvedata_provider(api_key: Optional[str] = None) -> TwelveDataProvider:
    """
    Pobierz singleton instancję providera
    
    Args:
        api_key: Opcjonalny klucz API
        
    Returns:
        TwelveDataProvider instance
    """
    global _provider
    
    if _provider is None:
        _provider = TwelveDataProvider(api_key)
    
    return _provider


# === Convenience functions ===

async def fetch_forex_ohlcv(
    symbol: str, 
    interval: str = "1m", 
    limit: int = 100
) -> Optional[Dict[str, List[float]]]:
    """
    Szybki helper do pobierania danych Forex
    
    Zwraca dict kompatybilny z istniejącym botem:
    {"opens": [...], "highs": [...], "lows": [...], "closes": [...], "volumes": [...]}
    """
    provider = get_twelvedata_provider()
    data = await provider.get_time_series(symbol, interval, limit)
    
    if data:
        return {
            "opens": data.opens,
            "highs": data.highs,
            "lows": data.lows,
            "closes": data.closes,
            "volumes": data.volumes,
            "timestamp": data.timestamp
        }
    
    return None


async def fetch_quote(symbol: str) -> Optional[float]:
    """Szybki helper do pobierania aktualnej ceny"""
    provider = get_twelvedata_provider()
    quote = await provider.get_quote(symbol)
    return quote.price if quote else None


# === Test ===
if __name__ == "__main__":
    async def test():
        provider = get_twelvedata_provider()
        
        print("=== Twelve Data Provider Test ===\n")
        
        # Health check
        healthy = await provider.health_check()
        print(f"API Health: {'✅ OK' if healthy else '❌ FAILED'}")
        
        if healthy:
            # Test quote
            quote = await provider.get_quote("EUR")
            if quote:
                print(f"\nEUR/USD Quote: {quote.price} ({quote.percent_change:+.2f}%)")
            
            # Test time series
            ohlcv = await provider.get_time_series("USDJPY", "5m", 20)
            if ohlcv:
                print(f"\nUSD/JPY OHLCV: {len(ohlcv.closes)} bars")
                print(f"  Last: O={ohlcv.opens[-1]:.3f} H={ohlcv.last_high:.3f} L={ohlcv.last_low:.3f} C={ohlcv.last_close:.3f}")
            
            # Test RSI from API
            rsi = await provider.get_technical_indicator("EUR", "rsi", period=14)
            if rsi:
                print(f"\nEUR RSI(14): {rsi[-1]:.2f}")
    
    asyncio.run(test())
