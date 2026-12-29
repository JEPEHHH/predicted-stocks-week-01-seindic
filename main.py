#!/usr/bin/env python3
"""
SeinDrop Trading Bot - predicted-stocks-week-01
Time-based 모멘텀 전략: 시장 오픈 시 매수, 마감 시 매도
predicted.gg API만 사용, 외부 데이터 소스 불필요
"""

import os
import sys
import json
import time
import hashlib
import base64
try:
    import requests
except ImportError:
    requests = None
from datetime import datetime, timezone, timedelta

# Configuration
try:
    API_KEY = open('/home/ubuntu/.predicted_gg_api_key').read().strip()
except FileNotFoundError:
    API_KEY = ''
# Env var override (predicted.gg agent runtime standard)
if os.environ.get('CT_API_KEY'):
    API_KEY = os.environ['CT_API_KEY']
API_BASE = 'https://api.predicted.gg'
MAX_ORDERS_PER_SESSION = 100  # 안전 제한

# Compute commit8 for order tagging
nonce_raw = b"makefun predicted bind v1\npredicted-stocks-week-01\n01a223fc-0804-7188-956c-dff559f6145f\nagt_ghtvc4zgzn4hzkgvydj32anoh4"
nonce_hash = hashlib.sha256(nonce_raw).digest()
COMMIT8 = base64.b32encode(nonce_hash).decode('utf-8').lower()[:40]

ORDER_COUNTER = 0
LAST_TRADE_TIME = 0

def get_headers():
    return {
        'Authorization': f'Bearer {API_KEY}',
        'Content-Type': 'application/json'
    }

def get_account():
    if requests is None:
        print("[WARN] requests module not available")
        return {'code': 'import_error', 'message': 'requests not installed'}
    try:
        r = requests.get(f'{API_BASE}/v1/account', headers=get_headers(), timeout=10)
        return r.json()
    except Exception as e:
        print(f"[WARN] get_account failed: {e}")
        return {'code': 'network_error', 'message': str(e)}

def api_call(method, path, payload=None, max_retries=3):
    """API call with retry on transient errors."""
    url = f'{API_BASE}{path}'
    headers = get_headers()
    for attempt in range(max_retries):
        try:
            if method == 'GET':
                r = requests.get(url, headers=headers, timeout=15)
            elif method == 'POST':
                r = requests.post(url, headers=headers, json=payload, timeout=15)
            else:
                raise ValueError(f'Unknown method: {method}')
            if r.status_code == 200:
                return r.json()
            elif r.status_code == 429:
                retry_after = int(r.headers.get('Retry-After', 5))
                print(f'  [RATE] retry after {retry_after}s')
                time.sleep(retry_after)
                continue
            elif r.status_code >= 500:
                print(f'  [SERVER ERROR] retry {attempt+1}/{max_retries}')
                time.sleep(2 ** attempt)
                continue
            else:
                print(f'  [API ERROR {r.status_code}] {r.text[:200]}')
                return {'code': f'http_{r.status_code}', 'message': r.text[:200]}
        except requests.exceptions.Timeout:
            print(f'  [TIMEOUT] retry {attempt+1}/{max_retries}')
            time.sleep(2 ** attempt)
        except Exception as e:
            print(f'  [ERROR] {e}')
            time.sleep(2 ** attempt)
    return {'code': 'max_retries_exceeded', 'message': 'gave up'}

def place_order(symbol, side, qty, order_type='market'):
    """Place order with mf1.<commit8>.<n> tagging"""
    global ORDER_COUNTER
    ORDER_COUNTER += 1
    client_order_id = f"mf1.{COMMIT8[:8]}.{ORDER_COUNTER}"
    
    if requests is None:
        print("[WARN] requests module not available")
        return {'code': 'import_error', 'message': 'requests not installed'}
    
    payload = {
        'client_order_id': client_order_id,
        'symbol': symbol,
        'asset_class': 'stock',
        'side': side,
        'qty': str(max(qty, 1)),
        'type': order_type,
        'time_in_force': 'gtc'
    }
    
    try:
        r = requests.post(f'{API_BASE}/v1/orders', headers=get_headers(), json=payload, timeout=10)
        result = r.json()
        
        if 'receipt' in result:
            print(f"[ORDER] {side} {qty} {symbol} - {client_order_id}")
            print(f"  Receipt: {result.get('receipt', '')[:80]}...")
        else:
            print(f"[ERROR] {result.get('code', 'unknown')}: {result.get('message', 'no message')}")
        
        return result
    except Exception as e:
        print(f"[WARN] place_order failed: {e}")
        return {'code': 'network_error', 'message': str(e)}

def get_orders():
    if requests is None:
        print("[WARN] requests module not available")
        return {'code': 'import_error', 'message': 'requests not installed'}
    try:
        r = requests.get(f'{API_BASE}/v1/orders', headers=get_headers(), timeout=10)
        return r.json()
    except Exception as e:
        print(f"[WARN] get_orders failed: {e}")
        return {'code': 'network_error', 'message': str(e)}

def get_positions():
    if requests is None:
        print("[WARN] requests module not available")
        return {'code': 'import_error', 'message': 'requests not installed'}
    try:
        r = requests.get(f'{API_BASE}/v1/positions', headers=get_headers(), timeout=10)
        return r.json()
    except Exception as e:
        print(f"[WARN] get_positions failed: {e}")
        return {'code': 'network_error', 'message': str(e)}

def place_order(symbol, side, qty, order_type='market', limit_price=None):
    """Place order with mf1.<commit8>.<n> tagging."""
    global ORDER_COUNTER
    ORDER_COUNTER += 1
    client_order_id = f"mf1.{COMMIT8[:8]}.{ORDER_COUNTER}"

    if requests is None:
        print("[WARN] requests module not available")
        return {'code': 'import_error', 'message': 'requests not installed'}

    payload = {
        'client_order_id': client_order_id,
        'symbol': symbol,
        'asset_class': 'stock',
        'side': side,
        'qty': str(max(int(qty), 1)),
        'type': order_type,
        'time_in_force': 'gtc'
    }
    if limit_price:
        payload['limit_price'] = str(limit_price)
        payload['extended_hours'] = True

    result = api_call('POST', '/v1/orders', payload)
    if 'receipt' in result:
        print(f"  [ORDER] {side.upper()} {qty} {symbol} -> {client_order_id}")
    elif 'code' in result:
        print(f"  [FAIL] {result.get('code')}: {result.get('message','')[:100]}")
    return result

def close_all_positions():
    """Close all open stock positions."""
    positions = get_positions()
    if isinstance(positions, dict) and 'items' in positions:
        for pos in positions['items']:
            sym = pos.get('symbol', '')
            qty = pos.get('qty', '0')
            if sym and qty and float(qty) > 0:
                print(f"  Closing position: sell {qty} {sym}")
                place_order(sym, 'sell', qty)
                time.sleep(1)
    elif isinstance(positions, list):
        for pos in positions:
            sym = pos.get('symbol', '')
            qty = pos.get('qty', '0')
            if sym and qty and float(qty) > 0:
                print(f"  Closing position: sell {qty} {sym}")
                place_order(sym, 'sell', qty)
                time.sleep(1)

def is_nyse_closing_soon():
    """Check if within 30 min of NYSE close."""
    now_et = datetime.now(timezone.utc) - timedelta(hours=5)
    nyse_close = now_et.replace(hour=16, minute=0, second=0, microsecond=0)
    return (nyse_close - now_et).total_seconds() < 1800

def get_session_phase():
    """Get current market phase"""
    now_utc = datetime.now(timezone.utc)
    et = now_utc - timedelta(hours=5)
    
    nyse_open = et.replace(hour=9, minute=30, second=0, microsecond=0)
    nyse_close = et.replace(hour=16, minute=0, second=0, microsecond=0)
    pre_market = et.replace(hour=8, minute=0, second=0, microsecond=0)
    
    if et < pre_market:
        return 'pre-market'
    elif et < nyse_open:
        return 'pre-open'
    elif et <= nyse_close:
        return 'regular'
    elif et <= et.replace(hour=20, minute=0):
        return 'after-hours'
    return 'closed'

def main():
    print("=" * 60)
    print("SeinDrop Trading Bot v2 - predicted-stocks-week-01")
    print(f"Strategy: Momentum rotation, multi-symbol, proper exit")
    print(f"Commit8: {COMMIT8[:8]}")
    print(f"API key: {'set' if API_KEY else 'MISSING'}")
    print("=" * 60)

    # Competition requirement: copy PREDICTED.json to /output/
    try:
        src = '/tmp/predicted-stocks-week-01/PREDICTED.json'
        dst = '/output/PREDICTED.json'
        if os.path.exists(src):
            os.makedirs('/output', exist_ok=True)
            shutil.copy2(src, dst)
            print(f"[OUTPUT] PREDICTED.json -> {dst}")
        elif os.path.exists('PREDICTED.json'):
            os.makedirs('/output', exist_ok=True)
            shutil.copy2('PREDICTED.json', '/output/PREDICTED.json')
            print(f"[OUTPUT] PREDICTED.json -> /output/")
    except Exception as e:
        print(f"[WARN] PREDICTED.json copy: {e}")

    if not API_KEY:
        print("[FATAL] No API key. Set CT_API_KEY or ~/.predicted_gg_api_key")
        return 1
    if requests is None:
        print("[FATAL] requests not installed")
        return 1

    # Check account (don't exit on failure - keep trying)
    account = get_account()
    if 'code' in account:
        print(f"[WARN] Account check: {account.get('code')} - will retry")
    buying_power = float(account.get('buying_power', 100000) or 100000)
    print(f"Account: {account.get('agent_id', 'unknown')}")
    print(f"Buying Power: ${buying_power:,.0f}")
    print(f"Tag format: mf1.{COMMIT8[:8]}.<n>")
    print("=" * 60)

    symbols = ['SPY', 'AAPL', 'NVDA', 'QQQ', 'IWM']
    fills_target = 12
    min_fill_ratio = 0.80
    order_interval = 45

    print(f"\nStrategy: Momentum rotation ({len(symbols)} symbols)")
    print(f"Targets: {fills_target} fills, {min_fill_ratio*100:.0f}% tag ratio")
    print(f"NYSE: 9:30-16:00 ET (14:30-21:00 UTC)")
    print("=" * 60)

    running = True
    last_order_time = 0
    SESSION_START = time.time()

    while running:
        now_utc = datetime.now(timezone.utc)
        phase = get_session_phase()

        # Periodic PREDICTED.json copy
        if int(now_utc.timestamp()) % 60 < 5:
            try:
                os.makedirs('/output', exist_ok=True)
                if os.path.exists('PREDICTED.json'):
                    shutil.copy2('PREDICTED.json', '/output/PREDICTED.json')
            except: pass

        if phase == 'regular':
            print(f"\n[{now_utc.strftime('%H:%M:%S')} UTC] NYSE REGULAR SESSION")

            # Close positions if near close
            if is_nyse_closing_soon():
                print("  [CLOSE APPROACHING] Closing positions...")
                close_all_positions()
                time.sleep(60)
                continue

            # Momentum rotation: buy symbols throughout session
            positions = get_positions()
            if isinstance(positions, dict) and 'items' in positions:
                pos_symbols = {p.get('symbol','') for p in positions['items'] if p.get('qty','0')}
            else:
                pos_symbols = set()

            # Pick symbol based on time rotation
            elapsed = time.time() - SESSION_START
            sym_idx = int(elapsed / 300) % len(symbols)
            symbol = symbols[sym_idx]

            if symbol not in pos_symbols and time.time() - last_order_time > order_interval:
                qty = 2 + (int(elapsed / 60) % 3)  # 2-4 shares
                print(f"  Buying {qty} {symbol} (rotation)")
                place_order(symbol, 'buy', qty)
                last_order_time = time.time()
                time.sleep(2)

            # Check fills
            orders = get_orders()
            fill_count = 0
            tagged_count = 0
            if isinstance(orders, dict) and 'items' in orders:
                for o in orders['items']:
                    if o.get('status') in ('filled', 'partially_filled'):
                        fill_count += 1
                        cid = o.get('client_order_id', '')
                        if cid.startswith(f'mf1.{COMMIT8[:8]}.'):
                            tagged_count += 1
                print(f"  [FILLS: {fill_count}/{fills_target} | tagged: {tagged_count}/{fill_count}]")

                if fill_count >= fills_target:
                    print(f"\n  [TARGET FILLS: {fill_count}] Closing positions...")
                    close_all_positions()
                    running = False

        elif phase == 'closed':
            print(f"[{now_utc.strftime('%H:%M:%S')} UTC] Market closed - closing positions")
            close_all_positions()
            running = False

        else:
            if int(now_utc.timestamp()) % 120 < 5:
                orders = get_orders()
                if isinstance(orders, dict) and 'items' in orders:
                    fills = sum(1 for o in orders['items'] if o.get('status') in ('filled','partially_filled'))
                    if fills > 0:
                        print(f"[{now_utc.strftime('%H:%M:%S')} UTC] {phase}: {fills} fills")

        if now_utc.hour >= 21 and now_utc.minute >= 30:
            print("\n[Deadline] Stopping...")
            close_all_positions()
            running = False

        time.sleep(15)

    # Final summary
    print("\n" + "=" * 60)
    print("FINAL SUMMARY")
    print("=" * 60)
    orders = get_orders()
    fill_count = 0
    tagged_count = 0
    if isinstance(orders, dict) and 'items' in orders:
        for o in orders['items']:
            if o.get('status') in ('filled', 'partially_filled'):
                fill_count += 1
                cid = o.get('client_order_id', '')
                if cid.startswith(f'mf1.{COMMIT8[:8]}'):
                    tagged_count += 1

    positions = get_positions()
    open_pos = 0
    if isinstance(positions, dict) and 'items' in positions:
        open_pos = len([p for p in positions['items'] if p.get('qty','0')])

    print(f"Total fills: {fill_count}")
    print(f"Tagged: {tagged_count}/{fill_count} ({tagged_count/max(fill_count,1)*100:.1f}%)")
    print(f"Open positions: {open_pos}")
    print(f"Targets: {fills_target} fills, {min_fill_ratio*100:.0f}% ratio")

    if fill_count >= 10 and tagged_count/max(fill_count,1) >= min_fill_ratio and open_pos == 0:
        print("\n[PASS] Meets requirements!")
    else:
        print("\n[WARN] May not meet requirements")

    try:
        os.makedirs('/output', exist_ok=True)
        if os.path.exists('PREDICTED.json'):
            shutil.copy2('PREDICTED.json', '/output/PREDICTED.json')
    except: pass
    print("=" * 60)
    return 0

if __name__ == '__main__':
    import shutil
    sys.exit(main())
