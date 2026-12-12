"""Deterministic DSS fixture with a private binary TC server and manual clock."""
from __future__ import annotations

import argparse
from pathlib import Path
import threading

from .engine import DssEngine
from .server import ApiServer, DssRuntime, TcServer


class LocalRuntime(DssRuntime):
    manual_clock = True
    def health(self):
        return {'status': 'unavailable' if self.runtime_error or self.engine.outbox_status()['backpressure'] else 'ready',
                'profile': 'deterministic-local-test' if self.manual_clock else 'local-automatic-test',
                'transport': 'HTTP and binary TCP', 'automatic_clock': not self.manual_clock,
                'kafka_publisher': False, 'outbox': self.engine.outbox_status()}


def create_servers(path, port=8085, *, http_listen='127.0.0.1'):
    engine = DssEngine(path)
    runtime = LocalRuntime(engine, bootstrap_servers='unused.local:9092', test_control=True)
    tcp = None
    try:
        tcp = TcServer(('127.0.0.1', 0), runtime)
        runtime.tc_address = tcp.server_address
        api = ApiServer((http_listen, port), runtime)
        return runtime, tcp, api
    except BaseException:
        if tcp:
            tcp.server_close()
        engine.close()
        raise


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port', type=int, default=8085)
    parser.add_argument('--http-listen', default='127.0.0.1',
                        help='HTTP bind address on the private simulation network')
    parser.add_argument('--database', type=Path, default=Path('var/dss.sqlite'))
    parser.add_argument('--automatic-clock', action='store_true', help='Allow Resume to advance the simulation clock')
    args = parser.parse_args(argv)
    runtime, tcp, api = create_servers(args.database, args.port, http_listen=args.http_listen)
    thread = threading.Thread(target=tcp.serve_forever, daemon=True)
    thread.start()
    if args.automatic_clock:
        runtime.manual_clock = False
        clock_thread = threading.Thread(target=runtime._tick_loop, name='dss-local-clock', daemon=True)
        runtime.threads = [clock_thread]
        clock_thread.start()
    print(f'DSS ready: http://{api.server_address[0]}:{api.server_port}/api/v1/state', flush=True)
    print('Automatic clock available.' if args.automatic_clock else 'Manual clock.', flush=True)
    try:
        api.serve_forever(poll_interval=0.1)
    except KeyboardInterrupt:
        pass
    finally:
        runtime.stop()
        tcp.shutdown()
        tcp.server_close()
        api.server_close()
        thread.join(timeout=5)
        runtime.engine.close()
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
