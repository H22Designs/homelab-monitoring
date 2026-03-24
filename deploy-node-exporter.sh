#!/bin/bash
# Deploy node_exporter to remote hosts
# Usage: ./deploy-node-exporter.sh <hostname> <ip> [password]

set -e

HOST="${1}"
IP="${2}"
PASS="${3:-i}"
NODE_EXP_VERSION="1.7.0"
SSH_OPTS="-o ConnectTimeout=5 -o StrictHostKeyChecking=no -o BatchMode=no"

if [ -z "$HOST" ] || [ -z "$IP" ]; then
    echo "Usage: $0 <hostname> <ip> [password]"
    echo "  Default password: i"
    exit 1
fi

echo "Deploying node_exporter to $HOST ($IP)..."

# Check if already installed
if sshpass -p "$PASS" ssh $SSH_OPTS root@$IP "which node_exporter" 2>/dev/null; then
    echo "node_exporter already installed on $HOST"
    sshpass -p "$PASS" ssh $SSH_OPTS root@$IP "systemctl status node_exporter" 2>/dev/null || true
    exit 0
fi

echo "Installing node_exporter on $HOST..."

# Create a local script and copy it over
cat > /tmp/install-node-exporter.sh << 'INSTALL_SCRIPT'
#!/bin/bash
cd /tmp
wget -q https://github.com/prometheus/node_exporter/releases/download/v1.7.0/node_exporter-1.7.0.linux-amd64.tar.gz
tar xzf node_exporter-1.7.0.linux-amd64.tar.gz
cp node_exporter-1.7.0.linux-amd64/node_exporter /usr/local/bin/
chmod +x /usr/local/bin/node_exporter
useradd --no-create-home --shell /bin/false node_exporter 2>/dev/null || true

cat > /etc/systemd/system/node_exporter.service << 'EOF'
[Unit]
Description=Prometheus Node Exporter
After=network-online.target
Wants=network-online.target

[Service]
User=node_exporter
Group=node_exporter
Type=simple
ExecStart=/usr/local/bin/node_exporter --web.listen-address=0.0.0.0:9100

[Install]
WantedBy=multi-user.target
EOF

systemctl daemon-reload
systemctl enable node_exporter
systemctl start node_exporter
echo "node_exporter installed and started"
INSTALL_SCRIPT

# Copy and execute
sshpass -p "$PASS" scp $SSH_OPTS /tmp/install-node-exporter.sh root@$IP:/tmp/
sshpass -p "$PASS" ssh $SSH_OPTS root@$IP "bash /tmp/install-node-exporter.sh"
rm -f /tmp/install-node-exporter.sh

echo "Done deploying to $HOST"
