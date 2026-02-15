#!/usr/bin/env python3
"""
TITAN V7 - RSI Scalping Bot with Jupiter Perps
Entry point for live trading

Features:
- 25% of portfolio per position
- 75% max daily drawdown protection (min 25% must remain)
- Jupiter Perps execution with USDC collateral
- Forex pairs: EUR, USDJPY
- RSI scalping strategy with 9 conditions
"""
import sys
import asyncio
import os
import logging
from pathlib import Path
from dotenv import load_dotenv

# Załaduj .env
env_path = Path(__file__).parent / ".env"
load_dotenv(env_path)

# Dodaj src do Python path
sys.path.insert(0, str(Path(__file__).parent / "src"))

from strategies.advanced_rsi_scalping.scalping_bot import RSIScalpingBot, BotConfig

# Setup logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s | %(levelname)s | %(message)s',
    datefmt='%Y-%m-%d %H:%M:%S',
    handlers=[
        logging.FileHandler(Path(__file__).parent / 'titan_v7.log'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)


async def main():
    """Główna funkcja uruchamiająca TITAN V7"""
    
    logger.info("=" * 70)
    logger.info("🚀 TITAN V7 - RSI Scalping Bot with Jupiter Perps")
    logger.info("=" * 70)
    
    # Sprawdź tryb
    mode = os.getenv("MODE", "dry_run")
    
    # Konfiguracja z .env
    config = BotConfig(
        private_key=os.getenv("PRIVATE_KEY"),
        rpc_url=os.getenv("RPC_URL"),
        leverage=int(os.getenv("LEVERAGE", "100")),
        tp_percent=float(os.getenv("TAKE_PROFIT_PERCENT", "0.1")) / 100,
        sl_percent=float(os.getenv("STOP_LOSS_PERCENT", "0.2")) / 100,
        position_size_percent=float(os.getenv("POSITION_SIZE_PERCENT", "25")),
        max_daily_drawdown_percent=float(os.getenv("MAX_DAILY_DRAWDOWN_PERCENT", "75")),
        trading_pairs=os.getenv("TRADING_PAIRS", "EUR,USDJPY").split(","),
        check_interval_seconds=60,
        max_open_positions=3,
        max_daily_trades=20
    )
    
    # Wyświetl konfigurację
    logger.info(f"📋 Configuration:")
    logger.info(f"   Mode: {mode.upper()}")
    logger.info(f"   Pairs: {config.trading_pairs}")
    logger.info(f"   Leverage: {config.leverage}x")
    logger.info(f"   TP: {config.tp_percent * 100}%")
    logger.info(f"   SL: {config.sl_percent * 100}%")
    logger.info(f"   Position Size: {config.position_size_percent}% of portfolio")
    logger.info(f"   Max Daily Drawdown: {config.max_daily_drawdown_percent}%")
    logger.info(f"   (Min 25% of daily balance must remain)")
    logger.info("=" * 70)
    
    # Sprawdź klucz prywatny
    if not config.private_key:
        logger.error("❌ PRIVATE_KEY not set!")
        logger.error("Set it in .env file")
        sys.exit(1)
    
    if mode != "live":
        logger.warning("⚠️ DRY RUN MODE - Signals analyzed but NOT executed")
        logger.warning("   Set MODE=live in .env to enable real trading")
    else:
        logger.info("🔴 LIVE MODE - Real trades will be executed!")
    
    # Uruchom bota
    bot = RSIScalpingBot(config)
    
    # Pobierz początkowy balans
    initial_balance = await bot.get_wallet_balance()
    if initial_balance and initial_balance > 0:
        logger.info(f"💰 Initial wallet balance: ${initial_balance:.2f} USDC")
        logger.info(f"   Position size (25%): ${initial_balance * 0.25:.2f} USDC")
        logger.info(f"   Min allowed balance (25%): ${initial_balance * 0.25:.2f} USDC")
    else:
        logger.warning("⚠️ Could not fetch wallet balance - will retry on first cycle")
    
    try:
        await bot.run()
    except KeyboardInterrupt:
        logger.info("Bot stopped by user")
        bot.stop()
    except Exception as e:
        logger.error(f"Bot crashed: {e}")
        raise


if __name__ == "__main__":
    asyncio.run(main())
