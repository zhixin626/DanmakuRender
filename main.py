import time
import argparse
import os
import sys
os.chdir(os.path.dirname(os.path.abspath(__file__)))

VERSION = '2026.05.01'

from DMR import DanmakuRender
from DMR.Config import Config
from DMR.utils.instance_lock import acquire_instance_lock, release_instance_lock
from DMR.utils.log_manager import configure_logging

if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--config', default='configs/global.yml')
    parser.add_argument('--debug', action='store_true')
    parser.add_argument('--version', action='store_true')
    parser.add_argument('--skip_update', action='store_true', help=argparse.SUPPRESS)
    args = parser.parse_args()

    if args.version:
        print(f'DanmakuRender-5 {VERSION}.')
        print('https://github.com/zhixin626/DanmakuRender')
        sys.exit(0)

    locked, config_dir = acquire_instance_lock(args.config)
    if not locked:
        print(f'[DanmakuRender] 检测到配置目录 {config_dir} 已有实例正在运行，已阻止重复启动。')
        sys.exit(1)

    config = Config(args.config)

    logger = configure_logging(
        args.config,
        config.global_config.get("logging_args") or {},
    )

    logger.debug(f'VERSION: {VERSION}')

    dmr = DanmakuRender(config, logger=logger, debug=args.debug)
    dmr.start()

    try:
        while 1:
            time.sleep(60)
    except KeyboardInterrupt:
        dmr.stop()
        release_instance_lock()
        sys.exit(0)
