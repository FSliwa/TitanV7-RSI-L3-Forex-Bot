"""
Supabase Database Manager
Handles all database operations for RSI + L3 Orderbook Bot
"""
import logging
from datetime import datetime, timezone
from typing import Dict, List, Optional, Any
from supabase import create_client, Client
from src.config.settings import settings

logger = logging.getLogger(__name__)


class SupabaseManager:
    """
    Zarządza połączeniem z Supabase i operacjami CRUD
    """
    
    def __init__(self):
        """Inicjalizuj połączenie z Supabase"""
        if not settings.SUPABASE_URL or not settings.SUPABASE_SERVICE_ROLE_KEY:
            raise ValueError("SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY must be set")
        
        self.client: Client = create_client(
            settings.SUPABASE_URL,
            settings.SUPABASE_SERVICE_ROLE_KEY
        )
        logger.info(f"✅ Connected to Supabase: {settings.SUPABASE_URL}")
    
    # =========================================================================
    # TRADES TABLE
    # =========================================================================
    
    async def insert_trade(self, trade_data: Dict[str, Any]) -> str:
        """
        Zapisz nowy trade do bazy danych
        
        Args:
            trade_data: Dict z danymi trade'u
            
        Returns:
            trade_id (UUID)
        """
        try:
            result = self.client.table('rsi_l3_trades').insert(trade_data).execute()
            trade_id = result.data[0]['id']
            logger.info(f"✅ Trade zapisany: {trade_id}")
            return trade_id
        except Exception as e:
            logger.error(f"❌ Błąd zapisu trade'u: {e}")
            raise
    
    async def update_trade(self, trade_id: str, update_data: Dict[str, Any]) -> None:
        """
        Aktualizuj istniejący trade (np. przy wyjściu)
        
        Args:
            trade_id: UUID trade'u
            update_data: Dict z danymi do aktualizacji
        """
        try:
            update_data['updated_at'] = datetime.now(timezone.utc).isoformat()
            self.client.table('rsi_l3_trades').update(update_data).eq('id', trade_id).execute()
            logger.info(f"✅ Trade zaktualizowany: {trade_id}")
        except Exception as e:
            logger.error(f"❌ Błąd aktualizacji trade'u {trade_id}: {e}")
            raise
    
    async def get_recent_trades(self, pair: str, limit: int = 20) -> List[Dict]:
        """
        Pobierz ostatnie zamknięte trade'y dla adaptacji multiplierów
        
        Args:
            pair: Symbol pary (np. 'BTCUSDT')
            limit: Ile trade'ów pobrać
            
        Returns:
            Lista dict z trade'ami
        """
        try:
            result = self.client.table('rsi_l3_trades') \
                .select('hold_time_minutes, pnl, pnl_percent, exit_time') \
                .eq('pair', pair) \
                .eq('status', 'closed') \
                .order('exit_time', desc=True) \
                .limit(limit) \
                .execute()
            
            return result.data
        except Exception as e:
            logger.error(f"❌ Błąd pobierania recent trades: {e}")
            return []
    
    async def get_open_trades(self, pair: str) -> List[Dict]:
        """
        Pobierz wszystkie otwarte trade'y
        
        Args:
            pair: Symbol pary
            
        Returns:
            Lista otwartych trade'ów
        """
        try:
            result = self.client.table('rsi_l3_trades') \
                .select('*') \
                .eq('pair', pair) \
                .eq('status', 'open') \
                .execute()
            
            return result.data
        except Exception as e:
            logger.error(f"❌ Błąd pobierania open trades: {e}")
            return []
    
    # =========================================================================
    # SIGNALS TABLE
    # =========================================================================
    
    async def log_signal(self, signal_data: Dict[str, Any]) -> None:
        """
        Zapisz sygnał (wykonany lub odrzucony)
        
        Args:
            signal_data: Dict z danymi sygnału
        """
        try:
            logger.info(f"📤 Attempting to save signal: {signal_data['direction']} {signal_data['pair']}")
            result = self.client.table('rsi_l3_trades').insert(signal_data).execute()
            logger.info(f"✅ Signal INSERT response: status_code={getattr(result, 'status_code', 'N/A')}, data={len(result.data) if result.data else 0} records")
            logger.debug(f"📊 Sygnał zapisany: {signal_data['direction']} @ {signal_data['signal_time']}")
        except Exception as e:
            logger.error(f"❌ Błąd zapisu sygnału: {e}", exc_info=True)
    
    # =========================================================================
    # ORDERBOOK SNAPSHOTS
    # =========================================================================
    
    async def save_orderbook_snapshot(self, snapshot_data: Dict[str, Any]) -> None:
        """
        Zapisz snapshot orderbooka
        
        Args:
            snapshot_data: Dict z danymi orderbooka
        """
        try:
            self.client.table('rsi_l3_orderbook_snapshots').insert(snapshot_data).execute()
            logger.debug(f"📸 Orderbook snapshot zapisany dla {snapshot_data['pair']}")
        except Exception as e:
            logger.error(f"❌ Błąd zapisu orderbook snapshot: {e}")
    
    # =========================================================================
    # PERFORMANCE STATS
    # =========================================================================
    
    async def calculate_and_save_daily_stats(self, pair: str, date: datetime) -> None:
        """
        Oblicz i zapisz statystyki dzienne
        
        Args:
            pair: Symbol pary
            date: Data (dzień)
        """
        try:
            # Pobierz wszystkie zamknięte trade'y z tego dnia
            start = date.replace(hour=0, minute=0, second=0, microsecond=0)
            end = start.replace(hour=23, minute=59, second=59)
            
            result = self.client.table('rsi_l3_trades') \
                .select('*') \
                .eq('pair', pair) \
                .eq('status', 'closed') \
                .gte('exit_time', start.isoformat()) \
                .lte('exit_time', end.isoformat()) \
                .execute()
            
            trades = result.data
            
            if not trades:
                logger.info(f"Brak trade'ów dla {pair} w dniu {date.date()}")
                return
            
            # Oblicz statystyki
            total_trades = len(trades)
            winning_trades = len([t for t in trades if t['pnl'] > 0])
            losing_trades = len([t for t in trades if t['pnl'] <= 0])
            win_rate = winning_trades / total_trades if total_trades > 0 else 0.0
            
            total_pnl = sum([t['pnl'] for t in trades])
            total_pnl_percent = sum([t['pnl_percent'] for t in trades])
            
            wins = [t['pnl'] for t in trades if t['pnl'] > 0]
            losses = [t['pnl'] for t in trades if t['pnl'] <= 0]
            
            avg_win = sum(wins) / len(wins) if wins else 0.0
            avg_loss = sum(losses) / len(losses) if losses else 0.0
            
            avg_hold_time = sum([t['hold_time_minutes'] for t in trades]) / total_trades
            avg_hold_winners = sum([t['hold_time_minutes'] for t in trades if t['pnl'] > 0]) / winning_trades if winning_trades > 0 else 0.0
            avg_hold_losers = sum([t['hold_time_minutes'] for t in trades if t['pnl'] <= 0]) / losing_trades if losing_trades > 0 else 0.0
            
            # Zapisz do bazy
            stats_data = {
                'pair': pair,
                'period_start': start.isoformat(),
                'period_end': end.isoformat(),
                'period_type': 'daily',
                'total_trades': total_trades,
                'winning_trades': winning_trades,
                'losing_trades': losing_trades,
                'win_rate': win_rate,
                'total_pnl': total_pnl,
                'total_pnl_percent': total_pnl_percent,
                'avg_win': avg_win,
                'avg_loss': avg_loss,
                'avg_hold_time_minutes': avg_hold_time,
                'avg_hold_time_winners': avg_hold_winners,
                'avg_hold_time_losers': avg_hold_losers
            }
            
            # Upsert (insert or update)
            self.client.table('rsi_l3_performance_stats').upsert(stats_data).execute()
            
            logger.info(f"✅ Daily stats zapisane dla {pair} ({date.date()}): {total_trades} trades, WR: {win_rate:.2%}, PnL: ${total_pnl:.2f}")
            
        except Exception as e:
            logger.error(f"❌ Błąd obliczania daily stats: {e}")
    
    # =========================================================================
    # UTILITY METHODS
    # =========================================================================
    
    def health_check(self) -> bool:
        """
        Sprawdź czy połączenie z Supabase działa
        
        Returns:
            True jeśli OK, False jeśli błąd
        """
        try:
            result = self.client.table('rsi_l3_trades').select('id').limit(1).execute()
            return True
        except Exception as e:
            logger.error(f"❌ Supabase health check failed: {e}")
            return False
