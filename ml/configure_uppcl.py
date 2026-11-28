"""Run from ml/ to configure FY 2026-27 base domestic tariff. No new dependencies."""
import argparse
import json
from pathlib import Path
from datetime import datetime

from src.tariffs import tariff_for  # single source of truth for UPPCL rates

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--category', choices=['urban','rural'], default='urban')
    p.add_argument('--load-kw', type=int, default=2, help='Contracted load in whole kW; non-lifeline only')
    args = p.parse_args()
    if args.load_kw < 2:
        p.error('This patch supports non-lifeline scenarios with contracted load >= 2 kW only.')
    path = Path(__file__).resolve().parent / 'config.json'
    cfg = json.loads(path.read_text(encoding='utf-8-sig'))
    if cfg.get('house_id') != 'BR02' or 'tariff' not in cfg:
        p.error('Expected BR02 config.json beside this script.')
    backup = path.with_name('config.backup-' + datetime.now().strftime('%Y%m%d-%H%M%S-%f') + '.json')
    backup.write_bytes(path.read_bytes())
    cfg['tariff'] = tariff_for(args.category,args.load_kw)
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(cfg, indent=2, ensure_ascii=False)+'\n', encoding='utf-8')
    tmp.replace(path)
    print('Backup:', backup)
    print(json.dumps(cfg['tariff'], indent=2))
    print('Restart FastAPI to reload the configuration.')

if __name__ == '__main__':
    main()
