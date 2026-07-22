module.exports = {
  apps: [{
    name: 'algo-t',
    script: 'run.py',
    interpreter: './venv/bin/python3',
    cwd: '/var/www/Algo-t',
    instances: 1,
    autorestart: true,
    watch: false,
    max_memory_restart: '512M',
    env: {
      PORT: 5002,
      FLASK_ENV: 'production',
    },
    error_file: '/var/www/Algo-t/logs/err.log',
    out_file: '/var/www/Algo-t/logs/out.log',
    log_date_format: 'YYYY-MM-DD HH:mm:ss',
  }]
};
