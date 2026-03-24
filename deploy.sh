#!/bin/bash
# ============================================================
# Homelab Monitoring Deployment Helper
# ============================================================
# This script helps deploy Telegraf configurations to remote hosts
# and validates the setup.
#
# Usage:
#   ./deploy.sh --help
#   ./deploy.sh --list          # List all hosts
#   ./deploy.sh --install <host> # Install Telegraf on a host
#   ./deploy.sh --config <host> # Deploy config to a host
#   ./deploy.sh --validate      # Validate InfluxDB/Grafana
#
# Requires: sshpass (for password auth) or ssh-key setup
# ============================================================

set -euo pipefail

# Configuration
INFLUX_URL="http://10.0.0.197:8086"
INFLUX_TOKEN="h22media-super-admin-token"
INFLUX_ORG="h22media"
INFLUX_BUCKET="h22bucket"
GRAFANA_URL="http://10.0.0.197:3000"
GRAFANA_USER="admin"
GRAFANA_PASS="admin"

# Host inventory (edit as needed)
declare -A HOSTS=(
  ["pvehpe"]="10.0.0.223"
  ["pve224"]="10.0.0.224"
  ["docker1"]="10.0.0.197"
  ["casaos2/docker2"]="10.0.0.194"
  ["casaos"]="10.0.0.134"
  ["homeassistant"]="10.0.0.180"
  ["truenas"]="10.0.0.204"
  ["windows1"]="10.0.0.45"
  ["cisco"]="10.0.0.2"
  ["canon printer"]="10.0.0.251"
  ["netgear router"]="10.0.0.1"
)

# Host types for config selection
declare -A HOST_TYPES=(
  ["pvehpe"]="proxmox"
  ["pve224"]="proxmox"
  ["docker1"]="docker"
  ["casaos2/docker2"]="docker"
  ["casaos"]="linux"
  ["homeassistant"]="linux"
  ["truenas"]="linux"
  ["windows1"]="windows"
  ["cisco"]="snmp-cisco"
  ["canon printer"]="snmp-printer"
  ["netgear router"]="snmp-netgear"
)

# Telegraf config directory
TELEGRAF_CONF_DIR="/root/homelab-monitoring/telegraf"
DASHBOARD_DIR="/root/homelab-monitoring/dashboards"

# Logging functions
log_info() { echo "[INFO]  $*"; }
log_warn() { echo "[WARN]  $*"; }
log_error() { echo "[ERROR] $*"; }
log_success() { echo "[SUCCESS] $*"; }

# Helper functions
show_help() {
  cat << EOF
Usage: $0 [OPTIONS]

Options:
  --help              Show this help message
  --list              List all configured hosts
  --install <host>    Install Telegraf on a host (requires SSH access)
  --config <host>     Deploy Telegraf config to a host
  --validate          Validate InfluxDB and Grafana setup
  --dashboards        Import all dashboards into Grafana
  --all               Install Telegraf on all Linux hosts (requires passwordless SSH)

Examples:
  $0 --list
  $0 --install pvehpe
  $0 --config pvehpe
  $0 --validate
  $0 --dashboards
EOF
}

list_hosts() {
  echo "Configured hosts:"
  echo "-----------------"
  for host in "${!HOSTS[@]}"; do
    ip="${HOSTS[$host]}"
    type="${HOST_TYPES[$host]:-unknown}"
    printf "  %-20s %15s (%s)\n" "$host" "$ip" "$type"
  done
}

validate_setup() {
  log_info "Validating InfluxDB connection..."
  if curl -s -f "${INFLUX_URL}/health" | grep -q '"status":"pass"'; then
    log_success "InfluxDB is healthy"
  else
    log_error "InfluxDB health check failed"
    return 1
  fi

  log_info "Validating Grafana connection..."
  if curl -s -o /dev/null -w "%{http_code}" -u "${GRAFANA_USER}:${GRAFANA_PASS}" "${GRAFANA_URL}/api/health" | grep -q "^200$"; then
    log_success "Grafana is healthy"
  else
    log_error "Grafana health check failed"
    return 1
  fi

  log_info "Checking InfluxDB org/bucket..."
  ORG_ID=$(curl -s -H "Authorization: Token ${INFLUX_TOKEN}" "${INFLUX_URL}/api/v2/orgs?org=${INFLUX_ORG}" | grep -o '"id":"[^"]*"' | cut -d'"' -f4)
  if [[ -n "${ORG_ID}" ]]; then
    log_success "Found org '${INFLUX_ORG}' with ID: ${ORG_ID}"
  else
    log_error "Could not find org '${INFLUX_ORG}'"
    return 1
  fi

  BUCKET_ID=$(curl -s -H "Authorization: Token ${INFLUX_TOKEN}" "${INFLUX_URL}/api/v2/buckets?name=${INFLUX_BUCKET}&org=${INFLUX_ORG}" | grep -o '"id":"[^"]*"' | head -1 | cut -d'"' -f4)
  if [[ -n "${BUCKET_ID}" ]]; then
    log_success "Found bucket '${INFLUX_BUCKET}' with ID: ${BUCKET_ID}"
  else
    log_error "Could not find bucket '${INFLUX_BUCKET}'"
    return 1
  fi

  log_info "Checking Grafana datasource..."
  DS_UID=$(curl -s -u "${GRAFANA_USER}:${GRAFANA_PASS}" "${GRAFANA_URL}/api/datasources/name/InfluxDB" | grep -o '"uid":"[^"]*"' | cut -d'"' -f4)
  if [[ -n "${DS_UID}" ]]; then
    log_success "Found InfluxDB datasource with UID: ${DS_UID}"
  else
    log_warn "InfluxDB datasource not found (may need to be created)"
  fi

  log_success "Validation complete"
  return 0
}

install_telegraf_linux() {
  local host="$1"
  local ip="${HOSTS[$host]}"
  
  log_info "Installing Telegraf on Linux host ${host} (${ip})..."
  
  # Install Telegraf repository and package
  ssh "${ip}" "
    set -euo pipefail
    if ! command -v telegraf &> /dev/null; then
      # Add InfluxData repository
      curl -s https://repos.influxdata.com/influxdata-archive_compat.key | sudo apt-key add -
      source /etc/os-release
      echo \"deb [signed-by=/usr/share/keyrings/influxdata-archive-compat.gpg] https://repos.influxdata.com/debian \${VERSION_CODENAME} main\" | sudo tee /etc/apt/sources.list.d/influxdata.list
      sudo apt-get update > /dev/null
      sudo apt-get install -y telegraf > /dev/null
      log_success \"Telegraf installed on ${host}\"
    else
      log_warn \"Telegraf already installed on ${host}\"
    fi
  " || log_error "Failed to install Telegraf on ${host}"
}

deploy_config() {
  local host="$1"
  local ip="${HOSTS[$host]}"
  local type="${HOST_TYPES[$host]}"
  
  if [[ -z "${type}" ]]; then
    log_error "Unknown host type for ${host}"
    return 1
  fi
  
  local config_file="${TELEGRAF_CONF_DIR}/${type}/telegraf.conf"
  if [[ ! -f "${config_file}" ]]; then
    log_error "Config file not found: ${config_file}"
    return 1
  fi
  
  log_info "Deploying ${type} config to ${host} (${ip})..."
  
  # Special handling for SNMP configs (run on central host)
  if [[ "${type}" == snmp-* ]]; then
    log_info "SNMP configs run on central host (docker1), copying to /etc/telegraf/telegraf.d/"
    sudo cp "${config_file}" "/etc/telegraf/telegraf.d/${host// /_}.conf"
    sudo systemctl restart telegraf
    log_success "SNMP config deployed and telegraf restarted"
    return 0
  fi
  
  # For Windows, just copy config (user must install Telegraf separately)
  if [[ "${type}" == "windows" ]];  then
    log_info "Windows config ready at ${config_file}"
    log_info "Please copy this file to C:\\Program Files\\Telegraf\\telegraf.conf on ${host}"
    log_info "Then install Telegraf as a service: telegraf.exe --service install"
    return 0
  fi
  
  # For Linux hosts, copy config and restart
  ssh "${ip}" "
    set -euo pipefail
    sudo mkdir -p /etc/telegraf/telegraf.d
    sudo tee /etc/telegraf/telegraf.d/${host}.conf > /dev/null < '${config_file}'
    sudo systemctl restart telegraf
    log_success \"Telegraf config deployed and restarted on ${host}\"
  " || log_error "Failed to deploy config to ${host}"
}

import_dashboards() {
  log_info "Importing dashboards into Grafana..."
  
  for dashboard_file in "${DASHBOARD_DIR}"/*.json; do
    dashboard_name=$(basename "${dashboard_file}" .json)
    log_info "Importing dashboard: ${dashboard_name}"
    
    response=$(curl -s -X POST -u "${GRAFANA_USER}:${GRAFANA_PASS}" \
      -H "Content-Type: application/json" \
      "${GRAFANA_URL}/api/dashboards/db" \
      -d @"${dashboard_file}")
    
    if echo "${response}" | grep -q '"status":"success"'; then
      uid=$(echo "${response}" | grep -o '"uid":"[^"]*"' | cut -d'"' -f4)
      log_success "Imported ${dashboard_name} (UID: ${uid})"
    else
      log_error "Failed to import ${dashboard_name}: ${response}"
    fi
  done
  
  log_success "Dashboard import complete"
}

# Main script logic
case "${1:-}" in
  --help|-h)
    show_help
    ;;
  --list)
    list_hosts
    ;;
  --install)
    if [[ -z "${2:-}" ]]; then
      log_error "Host name required"
      exit 1
    fi
    host="$2"
    if [[ -z "${HOSTS[$host]:-}" ]]; then
      log_error "Unknown host: ${host}"
      list_hosts
      exit 1
    fi
    case "${HOST_TYPES[$host]}" in
      linux|proxmox|docker)
        install_telegraf_linux "$host"
        ;;
      windows)
        log_info "Windows Telegraf installation: Download from https://portal.influxdata.com/downloads/"
        log_info "Then copy config from ${TELEGRAF_CONF_DIR}/windows/telegraf.conf"
        ;;
      snmp-*)
        log_info "SNMP monitoring runs centrally on docker1"
        ;;
      *)
        log_warn "No automated install for host type ${HOST_TYPES[$host]}"
        ;;
    esac
    ;;
  --config)
    if [[ -z "${2:-}" ]]; then
      log_error "Host name required"
      exit 1
    fi
    host="$2"
    if [[ -z "${HOSTS[$host]:-}" ]]; then
      log_error "Unknown host: ${host}"
      list_hosts
      exit 1
    fi
    deploy_config "$host"
    ;;
  --validate)
    validate_setup
    ;;
  --dashboards)
    import_dashboards
    ;;
  --all)
    log_info "Installing Telegraf on all Linux-type hosts..."
    for host in "${!HOSTS[@]}"; do
      type="${HOST_TYPES[$host]}"
      if [[ "${type}" == linux || "${type}" == proxmox || "${type}" == docker ]]; then
        deploy_config "$host"
      fi
    done
    log_success "Bulk deployment complete"
    ;;
  *)
    log_error "Unknown option: ${1:-}"
    show_help
    exit 1
    ;;
esac