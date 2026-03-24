# Homelab Monitoring Stack

This repository contains configurations for monitoring a homelab with:
- **InfluxDB 2.8** as the time-series database
- **Grafana 12.4** for visualization
- **Telegraf** as the metrics collection agent
- Pre-built dashboards for Proxmox, Docker, TrueNAS, Network, and Windows hosts

## Architecture

```
[Hosts] --> [Telegraf Agents] --> [InfluxDB 2.x] <-- [Grafana]
                                         ^
                                         |
                                   [SNMP Polling]
```

## Components

### 1. InfluxDB 2.8
- **URL**: `http://10.0.0.197:8086`
- **Organization**: `h22media`
- **Bucket**: `h22bucket` (infinite retention)
- **Admin User**: `admin` / `adminadmin`
- **API Token**: `h22media-super-admin-token`

### 2. Grafana 12.4
- **URL**: `http://10.0.0.197:3000`
- **Admin User**: `admin` / `admin`
- **Datasource**: InfluxDB (Flux) configured as `InfluxDB`

### 3. Telegraf Agents
Different configurations for different host types:
- **Linux**: Standard system metrics (CPU, memory, disk, network, etc.)
- **Proxmox**: Linux metrics + ZFS pools + VM/LXC stats (via API)
- **Docker**: Linux metrics + Docker container stats
- **Windows**: Windows Performance Counters
- **SNMP**: Cisco switch and Canon printer monitoring

## Host Inventory

| Hostname | IP Address | Type | Notes |
|----------|------------|------|-------|
| pvehpe | 10.0.0.223 | Proxmox | HPE DL380 Gen9 |
| pve224 | 10.0.0.224 | Proxmox | Second node |
| docker1 | 10.0.0.197 | Docker | This host (Grafana/InfluxDB) |
| casaos2/docker2 | 10.0.0.194 | Docker | CasaOS/Docker host |
| casaos | 10.0.0.134 | Linux | CasaOS server |
| homeassistant | 10.0.0.180 | Linux | Home Assistant |
| truenas | 10.0.0.204 | Linux | TrueNAS SCALE |
| windows1 | 10.0.0.45 | Windows | Windows 10/11 VM |
| cisco | 10.0.0.2 | SNMP | Cisco 2960L switch |
| canon printer | 10.0.0.251 | SNMP | Canon printer |
| netgear router | 10.0.0.1 | SNMP | Netgear router |

## Getting Started

### 1. Validate the Core Stack
```bash
cd /root/homelab-monitoring
./deploy.sh --validate
```

### 2. Install Telegraf on Hosts

#### Linux Hosts (Debian/Ubuntu/Proxmox/TrueNAS/CasaOS/Home Assistant)
```bash
# Example for Proxmox node 1
./deploy.sh --install pvehpe
./deploy.sh --config pvehpe
```

#### Windows Host
1. Download Telegraf for Windows from: https://portal.influxdata.com/downloads/
2. Extract to `C:\Program Files\Telegraf\`
3. Copy the config: `copy /root/homelab-monitoring/telegraf/windows/telegraf.conf C:\Program Files\Telegraf\telegraf.conf`
4. Install as service: `C:\Program Files\Telegraf\telegraf.exe --service install`

#### SNMP Devices
SNMP polling runs centrally on the docker1 host:
```bash
./deploy.sh --config cisco
./deploy.sh --config "canon printer"
```

### 3. Import Dashboards
```bash
./deploy.sh --dashboards
```

### 4. Access Dashboards
- **Overview**: http://10.0.0.197:3000/d/homelab-overview
- **Proxmox**: http://10.0.0.197:3000/d/proxmox-detail
- **Docker**: http://10.0.0.197:3000/d/docker-detail
- **TrueNAS**: http://10.0.0.197:3000/d/truenas-detail
- **Network**: http://10.0.0.197:3000/d/network-detail
- **Windows**: http://10.0.0.197:3000/d/windows-detail

## Directory Structure

```
homelab-monitoring/
├── deploy.sh              # Deployment helper script
├── README.md              # This file
├── telegraf/              # Telegraf configurations by host type
│   ├── linux/             # Standard Linux hosts
│   ├── proxmox/           # Proxmox VE nodes
│   ├── docker/            # Docker hosts
│   ├── windows/           # Windows hosts
│   ├── snmp-cisco/        # Cisco switch monitoring
│   └── snmp-printer/      # Canon printer monitoring
├── dashboards/            # Grafana dashboard JSON files
│   ├── overview.json      # Homelab overview
│   ├── proxmox-detail.json
│   ├── docker-detail.json
│   ├── truenas-detail.json
│   ├── network-detail.json
│   └── windows-detail.json
└── ...
```

## Configuration Details

### InfluxDB
- **Token**: `h22media-super-admin-token` (has read/write access to `h22bucket`)
- **Retention**: Bucket `h22bucket` has infinite retention (`0`)
- **Shard Group Duration**: Default (7 days)

### Telegraf
All Telegraf agents send to:
- **URL**: `http://10.0.0.197:8086`
- **Token**: `h22media-super-admin-token`
- **Organization**: `h22media`
- **Bucket**: `h22bucket`
- **Interval**: 30s collection, 60s flush

### Grafana
- **Datasource Name**: `InfluxDB`
- **Query Language**: Flux
- **Default Bucket**: `h22bucket`
- **Organization**: `h22media`

## Maintenance

### Checking Agent Status
```bash
# On Linux hosts
systemctl status telegraf
journalctl -u telegraf -f

# On Windows hosts
Check Services app for "Telegraf"
```

### Viewing Logs
```bash
# Central host (docker1)
journalctl -u telegraf -f

# Remote hosts
ssh <host> "journalctl -u telegraf -f"
```

### Updating Configurations
1. Edit the appropriate file in `/root/homelab-monitoring/telegraf/<type>/telegraf.conf`
2. Run `./deploy.sh --config <host>` to redeploy
3. Telegraf will automatically reload the configuration

## Troubleshooting

### No Data in InfluxDB
1. Check Telegraf status: `systemctl status telegraf`
2. Check Telegraf logs: `journalctl -u telegraf -f`
3. Verify network connectivity to `10.0.0.197:8086`
4. Validate token permissions

### Grafana Can't Query Data
1. Check datasource configuration: Configuration > Data Sources > InfluxDB
2. Test connection and save
3. Verify bucket and organization match Telegraf config
4. Check that measurements exist: 
   ```bash
   influx -token h22media-super-admin-token -org h22media -bucket h22bucket
   > import "influxdata/influxdb/schema"
   > schema.measurements(bucket: "h22bucket")
   ```

### SNMP Not Working
1. Verify SNMP community string is `h22media`
2. Check that UDP port 161 is open on the device
3. Test manually: `snmpwalk -v2c -c h22media 10.0.0.2 sysName.0`
4. Check Telegraf SNMP logs

## Security Notes

⚠️ **WARNING**: The current setup uses default/admin credentials for simplicity. In production:

1. Change InfluxDB admin password:
   ```bash
   influx user update -n admin -p <new_password>
   ```

2. Change Grafana admin password via UI

3. Create dedicated Telegraf users with limited tokens:
   ```bash
   # Create read-only token for Telegraf writes
   influx token create -o h22media --read-bucket h22bucket --write-bucket h22bucket
   ```

4. Consider using TLS for InfluxDB and Grafana

5. Restrict InfluxDB/Grafana to LAN only (already bound to 10.0.0.197)

## License
MIT - Feel free to adapt and extend for your homelab needs.
