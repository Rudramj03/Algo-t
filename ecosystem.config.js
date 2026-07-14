module.exports = {
  apps: [{
    name: 'algo-t',
    script: 'run.py',
    interpreter: '/home/cnadmin/.pyenv/versions/algo-t-env/bin/python',
    cwd: '/var/www/algo-t',
    instances: 1,
    autorestart: true,
    watch: false,
    max_memory_restart: '512M',
    env: {
      PORT: 6000,
      FLASK_ENV: 'production',
    },
    error_file: '/var/www/algo-t/logs/err.log',
    out_file: '/var/www/algo-t/logs/out.log',
    log_date_format: 'YYYY-MM-DD HH:mm:ss',
  }]
};
