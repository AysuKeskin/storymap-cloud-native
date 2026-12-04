#!/bin/bash
# Startup script for mysql-vm (Ubuntu 22.04). Rendered by Terraform.
# Installs MySQL 8.0 once, opens it to the VPC and creates the app database
# and user. On later boots it only makes sure the service is running.
set -euo pipefail

MARKER=/var/lib/storymap-mysql-initialized

if [ -f "$MARKER" ]; then
  systemctl start mysql
  exit 0
fi

export DEBIAN_FRONTEND=noninteractive
apt-get update -q
apt-get install -y -q mysql-server

cat > /etc/mysql/mysql.conf.d/zz-storymap.cnf <<'CNF'
[mysqld]
# Reachable from the VPC; the firewall allows 3306 only from GKE nodes/pods.
bind-address            = 0.0.0.0
mysqlx-bind-address     = 127.0.0.1
character-set-server    = utf8mb4
collation-server        = utf8mb4_unicode_ci
# e2-medium has 4 GB of RAM.
innodb_buffer_pool_size = 1536M
max_connections         = 300
slow_query_log          = 1
long_query_time         = 0.5
CNF
systemctl restart mysql

APP_PASSWORD=$(gcloud secrets versions access latest --secret=mysql-app-password --project=${project_id})

# root keeps auth_socket: it can log in only locally as the OS root user.
mysql <<SQL
CREATE DATABASE IF NOT EXISTS ${db_name} CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
CREATE USER IF NOT EXISTS '${db_user}'@'%' IDENTIFIED BY '$${APP_PASSWORD}';
ALTER USER '${db_user}'@'%' IDENTIFIED BY '$${APP_PASSWORD}';
GRANT ALL PRIVILEGES ON ${db_name}.* TO '${db_user}'@'%';
FLUSH PRIVILEGES;
SQL

touch "$MARKER"
echo "mysql-vm initialised"
