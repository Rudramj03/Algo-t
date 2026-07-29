"""Entrypoint for gevent-based server (production)."""
from gevent import monkey
monkey.patch_all()

from app import create_app, socketio, Config

if __name__ == '__main__':
    app = create_app()
    socketio.run(app, host=Config.BIND_HOST, port=Config.PORT, debug=False)
