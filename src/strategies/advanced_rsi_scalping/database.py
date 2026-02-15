"""
TITAN V7 - Dedicated Database Manager
Zarządza zapisem tradów, sygnałów i statystyk do dedykowanych tabel

Tabele:
- titan_v7_trades: Wykonane transakcje
- titan_v7_signals: Wszystkie sygnały (wykonane i odrzucone)
- titan_v7_daily_stats: Dzienne statystyki
"""
import os
import logging
from datetime import datetime, timezone, date
from typing import Dict, List, Optional, Any
from dataclasses import asdict

logger = logging.getLogger(__name__)

# Lazy import supabase
_supabase_client = None


def get_supabase_client():
    """Lazy initialization of Supabase client"""
    global _supabase_client
    
    if _supabase_client is None:
        try:
            from supabase import create_client
            
            url = os.getenv("SUPABASE_URL")
            key = os.getenv("SUPABASE_SERVICE_ROLE_KEY")
            
            if not url or not key:
                logger.warning("SUPABASE_URL or SUPABASE_SERVICE_ROLE_KEY not set")
                return None
            
            _supabase_client = create_client(url, key)
            logger.info(f"✅ Connected to Supabase: {url[:50]}...")
            
        except ImportError:
            logger.warning("supabase package not installed")
            return None
        except Exception as e:
            logger.error(f"Failed to connect to Supabase: {e}")
            return None
    
    return _supabase_client


class TitanV7Database:
    """
    Dedykowany manager bazy danych dla TITAN V7
    
    Wszystkie tabele są prefixowane 'titan_v7_' aby nie kolidować
    z innymi systemami.
    """
    
    # Nazwy tabel
    TABLE_TRADES = "titan_v7_trades"
    TABLE_SIGNALS = "titan_v7_signals"
    TABLE_DAILY_STATS = "titan_v7_daily_stats"
    
    def __init__(self):
        self.client = get_supabase_client()
        self._tables_verified = False
    
    def is_connected(self) -> bool:
        """Sprawdź czy połączenie z bazą jest aktywne"""
        return self.client is not None
    
    async def verify_tables(self) -> bool:
        """
        Sprawdź czy tabele istnieją
        """
        if self._tables_verified:
            return True
        
        if not self.client:
            return False
        
        try:
            # Próba prostego query - jeśli tabela nie istnieje, dostaniemy błąd
            self.client.table(self.TABLE_TRADES).select("id").limit(1).execute()
            self._tables_verified = True
            logger.info("✅ TITAN V7 database tables verified")
            return True
        except Exception as e:
            logger.error(f"❌ TITAN V7 tables not found. Run CREATE_TITAN_V7_TABLES.sql first! Error: {e}")
            return False
    
    # =========================================================================
    # TRADES
    # =========================================================================
    
    async def insert_trade(self, 
                           symbol: str,
                           side: str,
                           entry_price: float,
                           collateral_usd: float,
                           size_usd: float,
                           leverage: int,
                           take_profit_price: float,
                           stop_loss_price: float,
                           signal_score: int = 0,
                           signal_conditions: Optional[Dict] = None,
                           trading_mode: str = "unknown",
                           pattern_name: Optional[str] = None,
                           signature: Optional[str] = None,
                           wallet_balance_before: Optional[float] = None) -> Optional[str]:
        """
        Zapisz nowy trade do bazy
        
        Returns:
            trade_id (UUID) lub None jeśli błąd
        """
        if not self.client:
            logger.warning("Database not connected, trade not saved")
            return None
        
        try:
            trade_data = {
                "symbol": symbol,
                "side": side,
                "entry_price": entry_price,
                "entry_time": datetime.now(timezone.utc).isoformat(),
                "collateral_usd": collateral_usd,
                "size_usd": size_usd,
                "leverage": leverage,
                "take_profit_price": take_profit_price,
                "stop_loss_price": stop_loss_price,
                "signal_score": signal_score,
                "signal_conditions": signal_conditions,
                "trading_mode": trading_mode,
                "pattern_name": pattern_name,
                "signature": signature,
                "wallet_balance_before": wallet_balance_before,
                "status": "open"
            }
            
            result = self.client.table(self.TABLE_TRADES).insert(trade_data).execute()
            
            if result.data:
                trade_id = result.data[0]["id"]
                logger.info(f"✅ Trade saved to DB: {trade_id[:8]}... | {symbol} {side}")
                return trade_id
            
        except Exception as e:
            logger.error(f"❌ Failed to save trade: {e}")
        
        return None
    
    async def close_trade(self,
                          trade_id: str,
                          exit_price: float,
                          exit_reason: str,
                          pnl_usd: float,
                          pnl_percent: float,
                          wallet_balance_after: Optional[float] = None) -> bool:
        """
        Zamknij trade (aktualizuj z danymi wyjścia)
        
        Returns:
            True jeśli sukces
        """
        if not self.client:
            return False
        
        try:
            update_data = {
                "exit_price": exit_price,
                "exit_time": datetime.now(timezone.utc).isoformat(),
                "exit_reason": exit_reason,
                "pnl_usd": pnl_usd,
                "pnl_percent": pnl_percent,
                "wallet_balance_after": wallet_balance_after,
                "status": "closed"
            }
            
            self.client.table(self.TABLE_TRADES).update(update_data).eq("id", trade_id).execute()
            logger.info(f"✅ Trade closed: {trade_id[:8]}... | PnL: ${pnl_usd:.2f} ({pnl_percent:.2f}%)")
            return True
            
        except Exception as e:
            logger.error(f"❌ Failed to close trade {trade_id}: {e}")
            return False
    
    async def get_open_trades(self) -> List[Dict]:
        """Pobierz wszystkie otwarte trade'y"""
        if not self.client:
            return []
        
        try:
            result = self.client.table(self.TABLE_TRADES)\
                .select("*")\
                .eq("status", "open")\
                .execute()
            return result.data or []
        except Exception as e:
            logger.error(f"Error fetching open trades: {e}")
            return []
    
    async def get_recent_trades(self, limit: int = 20) -> List[Dict]:
        """Pobierz ostatnie trade'y"""
        if not self.client:
            return []
        
        try:
            result = self.client.table(self.TABLE_TRADES)\
                .select("*")\
                .order("entry_time", desc=True)\
                .limit(limit)\
                .execute()
            return result.data or []
        except Exception as e:
            logger.error(f"Error fetching recent trades: {e}")
            return []
    
    async def get_today_trades(self) -> List[Dict]:
        """Pobierz dzisiejsze trade'y"""
        if not self.client:
            return []
        
        try:
            today = date.today().isoformat()
            result = self.client.table(self.TABLE_TRADES)\
                .select("*")\
                .gte("entry_time", f"{today}T00:00:00Z")\
                .execute()
            return result.data or []
        except Exception as e:
            logger.error(f"Error fetching today's trades: {e}")
            return []
    
    # =========================================================================
    # SIGNALS
    # =========================================================================
    
    async def insert_signal(self,
                            symbol: str,
                            direction: Optional[str],
                            signal_valid: bool,
                            total_score: int,
                            min_score_required: int,
                            rejection_reason: Optional[str] = None,
                            rsi_value: Optional[float] = None,
                            rsi_passed: bool = False,
                            ema_passed: bool = False,
                            macd_passed: bool = False,
                            volume_passed: bool = False,
                            pattern_passed: bool = False,
                            pattern_name: Optional[str] = None,
                            session_passed: bool = False,
                            trading_mode: str = "unknown",
                            current_price: Optional[float] = None,
                            suggested_entry: Optional[float] = None,
                            suggested_tp: Optional[float] = None,
                            suggested_sl: Optional[float] = None,
                            executed: bool = False,
                            trade_id: Optional[str] = None) -> Optional[str]:
        """
        Zapisz sygnał (wykonany lub odrzucony)
        
        Returns:
            signal_id lub None
        """
        if not self.client:
            return None
        
        try:
            signal_data = {
                "symbol": symbol,
                "direction": direction,
                "signal_valid": signal_valid,
                "total_score": total_score,
                "min_score_required": min_score_required,
                "rejection_reason": rejection_reason,
                "rsi_value": rsi_value,
                "rsi_passed": rsi_passed,
                "ema_passed": ema_passed,
                "macd_passed": macd_passed,
                "volume_passed": volume_passed,
                "pattern_passed": pattern_passed,
                "pattern_name": pattern_name,
                "session_passed": session_passed,
                "trading_mode": trading_mode,
                "current_price": current_price,
                "suggested_entry": suggested_entry,
                "suggested_tp": suggested_tp,
                "suggested_sl": suggested_sl,
                "executed": executed,
                "trade_id": trade_id
            }
            
            result = self.client.table(self.TABLE_SIGNALS).insert(signal_data).execute()
            
            if result.data:
                return result.data[0]["id"]
                
        except Exception as e:
            logger.error(f"❌ Failed to save signal: {e}")
        
        return None
    
    # =========================================================================
    # DAILY STATS
    # =========================================================================
    
    async def update_daily_stats(self,
                                  starting_balance: Optional[float] = None,
                                  ending_balance: Optional[float] = None) -> bool:
        """
        Aktualizuj dzienne statystyki
        Automatycznie agreguje z tabeli trades
        """
        if not self.client:
            return False
        
        try:
            today = date.today().isoformat()
            
            # Pobierz dzisiejsze trade'y
            trades = await self.get_today_trades()
            closed_trades = [t for t in trades if t.get("status") == "closed"]
            
            # Oblicz statystyki
            total_trades = len(closed_trades)
            winning_trades = len([t for t in closed_trades if (t.get("pnl_usd") or 0) > 0])
            losing_trades = len([t for t in closed_trades if (t.get("pnl_usd") or 0) < 0])
            total_pnl = sum(t.get("pnl_usd") or 0 for t in closed_trades)
            
            # Trades by symbol
            trades_by_symbol = {}
            pnl_by_symbol = {}
            for t in closed_trades:
                sym = t.get("symbol", "unknown")
                trades_by_symbol[sym] = trades_by_symbol.get(sym, 0) + 1
                pnl_by_symbol[sym] = pnl_by_symbol.get(sym, 0) + (t.get("pnl_usd") or 0)
            
            # Best/Worst
            pnls = [t.get("pnl_usd") or 0 for t in closed_trades]
            best_trade = max(pnls) if pnls else None
            worst_trade = min(pnls) if pnls else None
            
            # Signals count
            try:
                signals_result = self.client.table(self.TABLE_SIGNALS)\
                    .select("signal_valid, executed")\
                    .gte("created_at", f"{today}T00:00:00Z")\
                    .execute()
                signals = signals_result.data or []
                total_signals = len(signals)
                signals_executed = len([s for s in signals if s.get("executed")])
                signals_rejected = len([s for s in signals if not s.get("signal_valid")])
            except:
                total_signals = 0
                signals_executed = 0
                signals_rejected = 0
            
            # Prepare upsert data
            stats_data = {
                "date": today,
                "total_trades": total_trades,
                "winning_trades": winning_trades,
                "losing_trades": losing_trades,
                "total_pnl_usd": total_pnl,
                "total_pnl_percent": (total_pnl / starting_balance * 100) if starting_balance else 0,
                "best_trade_pnl": best_trade,
                "worst_trade_pnl": worst_trade,
                "total_signals_generated": total_signals,
                "signals_executed": signals_executed,
                "signals_rejected": signals_rejected,
                "trades_by_symbol": trades_by_symbol,
                "pnl_by_symbol": pnl_by_symbol
            }
            
            if starting_balance is not None:
                stats_data["starting_balance"] = starting_balance
            if ending_balance is not None:
                stats_data["ending_balance"] = ending_balance
            
            # Upsert (insert or update)
            self.client.table(self.TABLE_DAILY_STATS).upsert(stats_data).execute()
            logger.debug(f"Daily stats updated for {today}")
            return True
            
        except Exception as e:
            logger.error(f"❌ Failed to update daily stats: {e}")
            return False
    
    async def get_performance_summary(self) -> Dict:
        """
        Pobierz podsumowanie wydajności
        """
        if not self.client:
            return {}
        
        try:
            result = self.client.table(self.TABLE_TRADES)\
                .select("pnl_usd, pnl_percent, symbol, side")\
                .eq("status", "closed")\
                .execute()
            
            trades = result.data or []
            
            if not trades:
                return {
                    "total_trades": 0,
                    "win_rate": 0,
                    "total_pnl": 0
                }
            
            total = len(trades)
            wins = len([t for t in trades if (t.get("pnl_usd") or 0) > 0])
            total_pnl = sum(t.get("pnl_usd") or 0 for t in trades)
            
            return {
                "total_trades": total,
                "winning_trades": wins,
                "losing_trades": total - wins,
                "win_rate": round(wins / total * 100, 2) if total > 0 else 0,
                "total_pnl": round(total_pnl, 2),
                "avg_pnl": round(total_pnl / total, 2) if total > 0 else 0
            }
            
        except Exception as e:
            logger.error(f"Error getting performance summary: {e}")
            return {}


# Singleton instance
_db_instance = None


def get_titan_v7_db() -> TitanV7Database:
    """Pobierz singleton instance bazy danych"""
    global _db_instance
    if _db_instance is None:
        _db_instance = TitanV7Database()
    return _db_instance
