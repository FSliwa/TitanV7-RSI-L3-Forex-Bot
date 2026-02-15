"""
Binance WebSocket Client
Handles real-time data streams: Klines, Orderbook, Trades
"""
import asyncio
import json
import logging
from typing import Dict, Any, Callable, List, Optional
from datetime import datetime, timezone
import websockets
import aiohttp
from src.config.settings import settings

logger = logging.getLogger(__name__)


class BinanceWebSocketClient:
    """
    WebSocket client dla Binance Futures/Spot
    Streamuje: klines, orderbook depth updates, aggregate trades
    """
    
    def __init__(self, pair: str = "BTCUSDT", use_futures: bool = True):
        """
        Args:
            pair: Trading pair (np. 'BTCUSDT')
            use_futures: True = futures, False = spot
        """
        self.pair = pair.lower()
        self.use_futures = use_futures
        self.ws_url = settings.BINANCE_WS_FUTURES if use_futures else settings.BINANCE_WS_SPOT
        
        # Callbacki dla różnych typów wiadomości
        self.on_kline: Optional[Callable] = None
        self.on_depth: Optional[Callable] = None
        self.on_trade: Optional[Callable] = None
        
        # WebSocket connections
        self.ws_connections: List[websockets.WebSocketClientProtocol] = []
        self.running = False
        
    async def start(self):
        """Uruchom wszystkie streamy równolegle (bez opóźnień)"""
        self.running = True
        
        # Uruchom wszystkie streamy równolegle - działa lepiej niż sekwencyjnie!
        await asyncio.gather(
            self._stream_klines(),
            self._stream_depth(),
            self._stream_trades(),
            return_exceptions=True
        )
    
    async def stop(self):
        """Zatrzymaj wszystkie streamy"""
        self.running = False
        for ws in self.ws_connections:
            await ws.close()
        logger.info("🛑 WebSocket streams stopped")
    
    async def get_orderbook_snapshot(self, limit: int = 50) -> Dict[str, Any]:
        """
        Pobierz pełny snapshot orderbooka przez REST API
        
        Args:
            limit: Ile poziomów (5, 10, 20, 50, 100, 500, 1000)
            
        Returns:
            Dict z 'bids', 'asks', 'lastUpdateId'
        """
        try:
            url = f"{settings.BINANCE_REST_FUTURES if self.use_futures else settings.BINANCE_REST_SPOT}/depth"
            params = {
                'symbol': self.pair.upper(),
                'limit': limit
            }
            
            async with aiohttp.ClientSession() as session:
                async with session.get(url, params=params, timeout=aiohttp.ClientTimeout(total=10)) as resp:
                    if resp.status == 200:
                        data = await resp.json()
                        return {
                            'bids': data.get('bids', []),
                            'asks': data.get('asks', []),
                            'lastUpdateId': data.get('lastUpdateId', 0)
                        }
                    else:
                        logger.error(f"❌ Failed to fetch orderbook: HTTP {resp.status}")
                        return None
        except Exception as e:
            logger.error(f"❌ Error fetching orderbook snapshot: {e}")
            return None
    
    # =========================================================================
    # KLINE STREAM (1-minute candles)
    # =========================================================================
    
    async def _stream_klines(self):
        """
        Stream 1-minutowych świec (klines)
        Callback: on_kline(kline_data)
        """
        stream = f"{self.pair}@kline_{settings.TIMEFRAME}"
        
        if self.use_futures:
            ws_url = f"{self.ws_url}?streams={stream}"
        else:
            ws_url = f"{self.ws_url}/{stream}"
        
        logger.info(f"🔌 Connecting to Kline stream: {ws_url}")
        
        try:
            # Parametry połączenia z większym timeoutem i keepalive
            async with websockets.connect(
                ws_url,
                ping_interval=20,      # Ping co 20s
                ping_timeout=10,       # Timeout pongu 10s
                close_timeout=10,      # Timeout zamknięcia 10s
                max_size=10**7,        # 10MB max message size
                compression=None       # Wyłącz kompresję dla szybkości
            ) as ws:
                self.ws_connections.append(ws)
                logger.info(f"✅ Kline stream connected: {self.pair}")
                
                while self.running:
                    try:
                        message = await asyncio.wait_for(ws.recv(), timeout=30)
                        data = json.loads(message)
                        
                        # Binance futures format ma "data" wrapper
                        if 'data' in data:
                            kline_data = data['data']['k']
                        else:
                            kline_data = data['k']
                        
                        # Wywołaj callback jeśli zdefiniowany
                        if self.on_kline and kline_data['x']:  # x = is_closed
                            await self.on_kline({
                                'symbol': kline_data['s'],
                                'timestamp': kline_data['t'],
                                'open': float(kline_data['o']),
                                'high': float(kline_data['h']),
                                'low': float(kline_data['l']),
                                'close': float(kline_data['c']),
                                'volume': float(kline_data['v']),
                                'close_time': kline_data['T'],
                                'is_closed': kline_data['x']
                            })
                    
                    except asyncio.TimeoutError:
                        # Ping/pong
                        await ws.ping()
                        continue
                    except json.JSONDecodeError as e:
                        logger.error(f"❌ JSON decode error (kline): {e}")
                        continue
                        
        except Exception as e:
            logger.error(f"❌ Kline stream error: {e}")
            if self.running:
                logger.info("🔄 Reconnecting kline stream in 5s...")
                await asyncio.sleep(5)
                await self._stream_klines()
    
    # =========================================================================
    # DEPTH STREAM (orderbook updates)
    # =========================================================================
    
    async def _stream_depth(self):
        """
        Stream aktualizacji orderbooka (L2)
        Callback: on_depth(depth_data)
        
        UWAGA: Binance depth stream wysyła TYLKO zmiany (updates).
        Potrzebujemy najpierw pobrać pełny snapshot przez REST API,
        a potem aplikować updates.
        """
        stream = f"{self.pair}@depth@100ms"
        
        if self.use_futures:
            ws_url = f"{self.ws_url}?streams={stream}"
        else:
            ws_url = f"{self.ws_url}/{stream}"
        
        logger.info(f"🔌 Connecting to Depth stream: {ws_url}")
        
        # Pobierz pełny orderbook snapshot
        logger.info(f"📥 Fetching full orderbook snapshot for {self.pair.upper()}...")
        snapshot = await self.get_orderbook_snapshot()
        
        if not snapshot:
            logger.error(f"❌ Failed to fetch orderbook snapshot for {self.pair}")
            return
        
        # Zbuduj lokalny orderbook
        local_orderbook = {
            'bids': {float(price): float(qty) for price, qty in snapshot['bids'][:50]},
            'asks': {float(price): float(qty) for price, qty in snapshot['asks'][:50]},
            'lastUpdateId': snapshot.get('lastUpdateId', 0)
        }
        
        logger.info(f"✅ [{self.pair.upper()}] Loaded snapshot: {len(local_orderbook['bids'])} bids, {len(local_orderbook['asks'])} asks")
        
        try:
            # Parametry połączenia z większym timeoutem i keepalive
            async with websockets.connect(
                ws_url,
                ping_interval=20,      # Ping co 20s
                ping_timeout=10,       # Timeout pongu 10s
                close_timeout=10,      # Timeout zamknięcia 10s
                max_size=10**7,        # 10MB max message size
                compression=None       # Wyłącz kompresję dla szybkości
            ) as ws:
                self.ws_connections.append(ws)
                logger.info(f"✅ Depth stream connected: {self.pair}")
                
                while self.running:
                    try:
                        message = await asyncio.wait_for(ws.recv(), timeout=30)
                        data = json.loads(message)
                        
                        # Binance futures format
                        if 'data' in data:
                            depth_data = data['data']
                        else:
                            depth_data = data
                        
                        # Aplikuj updates do lokalnego orderbooka
                        update_id = depth_data.get('u', 0)
                        
                        # Ignoruj stare updates
                        if update_id <= local_orderbook['lastUpdateId']:
                            continue
                        
                        # Aktualizuj bids
                        for price_str, qty_str in depth_data.get('b', []):
                            price = float(price_str)
                            qty = float(qty_str)
                            if qty == 0:
                                # Usuń poziom
                                local_orderbook['bids'].pop(price, None)
                            else:
                                # Dodaj/zaktualizuj
                                local_orderbook['bids'][price] = qty
                        
                        # Aktualizuj asks
                        for price_str, qty_str in depth_data.get('a', []):
                            price = float(price_str)
                            qty = float(qty_str)
                            if qty == 0:
                                # Usuń poziom
                                local_orderbook['asks'].pop(price, None)
                            else:
                                # Dodaj/zaktualizuj
                                local_orderbook['asks'][price] = qty
                        
                        local_orderbook['lastUpdateId'] = update_id
                        
                        # Wywołaj callback ze zaktualizowanym orderbookiem
                        if self.on_depth:
                            # Sortuj i konwertuj na listy
                            sorted_bids = sorted(local_orderbook['bids'].items(), key=lambda x: x[0], reverse=True)[:50]
                            sorted_asks = sorted(local_orderbook['asks'].items(), key=lambda x: x[0])[:50]
                            
                            orderbook_data = {
                                'symbol': depth_data.get('s', self.pair.upper()),
                                'bids': [[price, qty] for price, qty in sorted_bids],
                                'asks': [[price, qty] for price, qty in sorted_asks],
                                'timestamp': depth_data.get('E', int(datetime.now(timezone.utc).timestamp() * 1000))
                            }
                            
                            # DEBUG: Log orderbook size pierwszy raz
                            if not hasattr(self, '_logged_orderbook_size'):
                                logger.info(f"📊 [{self.pair.upper()}] Orderbook maintained: {len(orderbook_data['bids'])} bids, {len(orderbook_data['asks'])} asks")
                                if len(orderbook_data['bids']) > 0:
                                    logger.info(f"   Best bid: ${orderbook_data['bids'][0][0]:.2f} x {orderbook_data['bids'][0][1]}")
                                if len(orderbook_data['asks']) > 0:
                                    logger.info(f"   Best ask: ${orderbook_data['asks'][0][0]:.2f} x {orderbook_data['asks'][0][1]}")
                                self._logged_orderbook_size = True
                            
                            await self.on_depth(orderbook_data)
                    
                    except asyncio.TimeoutError:
                        await ws.ping()
                        continue
                    except json.JSONDecodeError as e:
                        logger.error(f"❌ JSON decode error (depth): {e}")
                        continue
                        
        except Exception as e:
            logger.error(f"❌ Depth stream error: {e}")
            if self.running:
                logger.info("🔄 Reconnecting depth stream in 5s...")
                await asyncio.sleep(5)
                await self._stream_depth()
    
    # =========================================================================
    # TRADE STREAM (aggregate trades)
    # =========================================================================
    
    async def _stream_trades(self):
        """
        Stream aggregate trades (agresywne zlecenia)
        Callback: on_trade(trade_data)
        """
        stream = f"{self.pair}@aggTrade"
        
        if self.use_futures:
            ws_url = f"{self.ws_url}?streams={stream}"
        else:
            ws_url = f"{self.ws_url}/{stream}"
        
        logger.info(f"🔌 Connecting to Trade stream: {ws_url}")
        
        try:
            # Parametry połączenia z większym timeoutem i keepalive
            async with websockets.connect(
                ws_url,
                ping_interval=20,      # Ping co 20s
                ping_timeout=10,       # Timeout pongu 10s
                close_timeout=10,      # Timeout zamknięcia 10s
                max_size=10**7,        # 10MB max message size
                compression=None       # Wyłącz kompresję dla szybkości
            ) as ws:
                self.ws_connections.append(ws)
                logger.info(f"✅ Trade stream connected: {self.pair}")
                
                while self.running:
                    try:
                        message = await asyncio.wait_for(ws.recv(), timeout=30)
                        data = json.loads(message)
                        
                        # Binance futures format
                        if 'data' in data:
                            trade_data = data['data']
                        else:
                            trade_data = data
                        
                        # Wywołaj callback
                        if self.on_trade:
                            await self.on_trade({
                                'symbol': trade_data.get('s', self.pair.upper()),
                                'price': float(trade_data['p']),
                                'quantity': float(trade_data['q']),
                                'timestamp': trade_data['T'],
                                'is_buyer_maker': trade_data['m'],  # True = sell, False = buy
                                'side': 'sell' if trade_data['m'] else 'buy'
                            })
                    
                    except asyncio.TimeoutError:
                        await ws.ping()
                        continue
                    except json.JSONDecodeError as e:
                        logger.error(f"❌ JSON decode error (trade): {e}")
                        continue
                        
        except Exception as e:
            logger.error(f"❌ Trade stream error: {e}")
            if self.running:
                logger.info("🔄 Reconnecting trade stream in 5s...")
                await asyncio.sleep(5)
                await self._stream_trades()


# =========================================================================
# REST API CLIENT (dla snapshots)
# =========================================================================

import aiohttp

class BinanceRESTClient:
    """
    REST API client dla Binance
    Pobiera: pełne snapshoty orderbooka, historyczne klines
    """
    
    def __init__(self, use_futures: bool = True):
        self.base_url = settings.BINANCE_REST_FUTURES if use_futures else settings.BINANCE_REST_SPOT
        self.session: Optional[aiohttp.ClientSession] = None
    
    async def __aenter__(self):
        self.session = aiohttp.ClientSession()
        return self
    
    async def __aexit__(self, *args):
        if self.session:
            await self.session.close()
    
    async def get_orderbook_snapshot(self, symbol: str, limit: int = 1000) -> Dict[str, Any]:
        """
        Pobierz pełny snapshot orderbooka (L2)
        
        Args:
            symbol: Trading pair (np. 'BTCUSDT')
            limit: Głębokość (5, 10, 20, 50, 100, 500, 1000)
            
        Returns:
            Dict z bids i asks
        """
        url = f"{self.base_url}/depth"
        params = {'symbol': symbol, 'limit': limit}
        
        try:
            async with self.session.get(url, params=params) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    return {
                        'symbol': symbol,
                        'bids': [[float(p), float(q)] for p, q in data['bids']],
                        'asks': [[float(p), float(q)] for p, q in data['asks']],
                        'timestamp': data.get('lastUpdateId', int(datetime.now(timezone.utc).timestamp() * 1000))
                    }
                else:
                    logger.error(f"❌ Orderbook snapshot error: {resp.status}")
                    return {'bids': [], 'asks': [], 'timestamp': 0}
        except Exception as e:
            logger.error(f"❌ Orderbook snapshot exception: {e}")
            return {'bids': [], 'asks': [], 'timestamp': 0}
    
    async def get_historical_klines(self, symbol: str, interval: str = '1m', limit: int = 500) -> List[Dict]:
        """
        Pobierz historyczne klines
        
        Args:
            symbol: Trading pair
            interval: Timeframe ('1m', '5m', etc.)
            limit: Ile świec (max 1500)
            
        Returns:
            Lista dict z klines
        """
        url = f"{self.base_url}/klines"
        params = {'symbol': symbol, 'interval': interval, 'limit': limit}
        
        try:
            async with self.session.get(url, params=params) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    return [
                        {
                            'timestamp': k[0],
                            'open': float(k[1]),
                            'high': float(k[2]),
                            'low': float(k[3]),
                            'close': float(k[4]),
                            'volume': float(k[5]),
                            'close_time': k[6]
                        }
                        for k in data
                    ]
                else:
                    logger.error(f"❌ Historical klines error: {resp.status}")
                    return []
        except Exception as e:
            logger.error(f"❌ Historical klines exception: {e}")
            return []
