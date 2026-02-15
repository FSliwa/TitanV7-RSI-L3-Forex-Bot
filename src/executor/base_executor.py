"""
Base Executor - Abstract class for trade execution
===================================================
Definiuje interfejs dla wszystkich executorów (Drift, Jupiter, etc.)
"""

import logging
from abc import ABC, abstractmethod
from typing import Dict, Any, Optional
from dataclasses import dataclass
from enum import Enum
from datetime import datetime

logger = logging.getLogger(__name__)


class OrderSide(Enum):
    LONG = "long"
    SHORT = "short"


class OrderType(Enum):
    MARKET = "market"
    LIMIT = "limit"


class PositionStatus(Enum):
    OPEN = "open"
    CLOSED = "closed"
    LIQUIDATED = "liquidated"


@dataclass
class Position:
    """Reprezentacja pozycji perpetual"""
    id: str
    symbol: str  # BTC-PERP, ETH-PERP
    side: OrderSide
    size: float  # W jednostkach base asset (np. 0.01 BTC)
    entry_price: float
    leverage: int
    margin: float  # USDC
    unrealized_pnl: float = 0.0
    liquidation_price: float = 0.0
    stop_loss: Optional[float] = None
    take_profit: Optional[float] = None
    opened_at: datetime = None
    status: PositionStatus = PositionStatus.OPEN


@dataclass
class Order:
    """Reprezentacja zlecenia"""
    id: str
    symbol: str
    side: OrderSide
    order_type: OrderType
    size: float
    price: Optional[float] = None  # None for market orders
    reduce_only: bool = False
    post_only: bool = False


@dataclass
class TradeResult:
    """Wynik transakcji"""
    success: bool
    order_id: Optional[str] = None
    position_id: Optional[str] = None
    tx_signature: Optional[str] = None
    fill_price: Optional[float] = None
    fill_size: Optional[float] = None
    fees: float = 0.0
    error: Optional[str] = None
    
    def __str__(self):
        if self.success:
            tx_ref = self.tx_signature or self.order_id or "n/a"
            tx_short = f"{tx_ref[:8]}..." if len(tx_ref) > 8 else tx_ref
            return f"✅ Order filled: {self.fill_size} @ {self.fill_price} (tx: {tx_short})"
        return f"❌ Order failed: {self.error}"


class BaseExecutor(ABC):
    """
    Abstrakcyjna klasa bazowa dla executorów.
    Wszystkie platformy (Drift, Jupiter) muszą implementować te metody.
    """
    
    def __init__(self, wallet):
        self.wallet = wallet
        self.connected = False
    
    @abstractmethod
    async def connect(self) -> bool:
        """Połącz się z platformą"""
        pass
    
    @abstractmethod
    async def disconnect(self):
        """Rozłącz się z platformą"""
        pass
    
    @abstractmethod
    async def get_account_info(self) -> Dict[str, Any]:
        """Pobierz informacje o koncie (balanse, equity, margin)"""
        pass
    
    @abstractmethod
    async def get_positions(self) -> list[Position]:
        """Pobierz otwarte pozycje"""
        pass
    
    @abstractmethod
    async def get_position(self, symbol: str) -> Optional[Position]:
        """Pobierz pozycję dla danego symbolu"""
        pass
    
    @abstractmethod
    async def open_position(
        self,
        symbol: str,
        side: OrderSide,
        size: float,
        leverage: int = 1,
        stop_loss: Optional[float] = None,
        take_profit: Optional[float] = None
    ) -> TradeResult:
        """Otwórz nową pozycję"""
        pass
    
    @abstractmethod
    async def close_position(
        self,
        symbol: str,
        size: Optional[float] = None  # None = close all
    ) -> TradeResult:
        """Zamknij pozycję (całą lub częściowo)"""
        pass
    
    @abstractmethod
    async def set_stop_loss(self, symbol: str, price: float) -> TradeResult:
        """Ustaw/zmień stop loss"""
        pass
    
    @abstractmethod
    async def set_take_profit(self, symbol: str, price: float) -> TradeResult:
        """Ustaw/zmień take profit"""
        pass
    
    @abstractmethod
    async def get_market_price(self, symbol: str) -> float:
        """Pobierz aktualną cenę rynkową"""
        pass
    
    @abstractmethod
    async def get_funding_rate(self, symbol: str) -> float:
        """Pobierz funding rate"""
        pass
    
    # ==========================================================================
    # Utility methods (wspólne dla wszystkich executorów)
    # ==========================================================================
    
    def calculate_position_size(
        self,
        account_balance: float,
        risk_percent: float,
        entry_price: float,
        stop_loss_price: float,
        leverage: int = 1
    ) -> float:
        """
        Oblicz wielkość pozycji na podstawie ryzyka.
        
        Args:
            account_balance: Balans konta w USDC
            risk_percent: % konta do zaryzykowania (np. 0.01 = 1%)
            entry_price: Cena wejścia
            stop_loss_price: Cena stop loss
            leverage: Dźwignia
            
        Returns:
            Wielkość pozycji w jednostkach base asset
        """
        risk_amount = account_balance * risk_percent
        price_diff = abs(entry_price - stop_loss_price)
        
        if price_diff == 0:
            return 0
        
        # Size = Risk / (Entry - SL)
        position_size = risk_amount / price_diff
        
        # Z dźwignią możemy kontrolować większą pozycję
        # ale nasz rzeczywisty risk pozostaje taki sam
        
        return position_size
    
    def calculate_liquidation_price(
        self,
        entry_price: float,
        side: OrderSide,
        leverage: int,
        maintenance_margin: float = 0.05  # 5% default
    ) -> float:
        """
        Oblicz cenę likwidacji.
        
        Args:
            entry_price: Cena wejścia
            side: LONG lub SHORT
            leverage: Dźwignia
            maintenance_margin: Wymagana margin procentowo
        """
        if side == OrderSide.LONG:
            # Likwidacja gdy cena spada
            liq_price = entry_price * (1 - (1 / leverage) + maintenance_margin)
        else:
            # Likwidacja gdy cena rośnie
            liq_price = entry_price * (1 + (1 / leverage) - maintenance_margin)
        
        return liq_price
