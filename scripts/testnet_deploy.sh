#!/usr/bin/env bash
# Safe, step-by-step Bittensor 11.3.11 Testnet deployment helper for RTLForge.
# Never stores wallets inside this repository (uses default ~/.bittensor/wallets).
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BTCLI="${ROOT_DIR}/.venv/bin/btcli"
NETWORK="${BT_NETWORK:-test}"
OWNER_WALLET="${OWNER_WALLET:-rtlforge_owner}"
VALIDATOR_WALLET="${VALIDATOR_WALLET:-rtlforge_validator}"
MINER_WALLET="${MINER_WALLET:-rtlforge_miner}"

if [[ ! -x "${BTCLI}" ]]; then
  echo "Error: ${BTCLI} not found. Create .venv and install rtlforge first." >&2
  exit 1
fi

usage() {
  cat <<EOF
Usage: $0 <command> [args]

Commands (Bittensor 11.3.11, network=${NETWORK}):
  check-cost                     Query live Testnet subnet registration lock cost
  create-wallets                 Create owner, validator, and miner wallets in ~/.bittensor/wallets
  show-balances                  Show owner/validator/miner balances on ${NETWORK}
  create-subnet                  Register a new RTLForge subnet on ${NETWORK} (requires >=1.0 tTAO)
  start-subnet <NETUID>          Activate emissions on <NETUID> via 'btcli hparams start'
  register-neurons <NETUID>      Register validator & miner hotkeys on <NETUID>
  serve-miner <NETUID> <IP> <PORT>
                                 Publish miner HTTP endpoint on-chain via 'btcli tx serve-axon'
  inspect <NETUID>               Show subnet status and metagraph for <NETUID>
EOF
}

CMD="${1:-help}"
case "${CMD}" in
  check-cost)
    "${BTCLI}" --network "${NETWORK}" subnet create-cost
    ;;
  create-wallets)
    "${BTCLI}" wallet create --wallet "${OWNER_WALLET}" --wallet-hotkey default
    "${BTCLI}" wallet create --wallet "${VALIDATOR_WALLET}" --wallet-hotkey default
    "${BTCLI}" wallet create --wallet "${MINER_WALLET}" --wallet-hotkey default
    echo "Owner public address (request >=2 tTAO from Bittensor Discord #testnet faucet):"
    "${BTCLI}" --network "${NETWORK}" wallet show --wallet "${OWNER_WALLET}"
    ;;
  show-balances)
    for w in "${OWNER_WALLET}" "${VALIDATOR_WALLET}" "${MINER_WALLET}"; do
      echo "=== ${w} ==="
      "${BTCLI}" --network "${NETWORK}" wallet balance --wallet "${w}" || true
    done
    ;;
  create-subnet)
    "${BTCLI}" --network "${NETWORK}" subnet create --wallet "${OWNER_WALLET}"
    ;;
  start-subnet)
    NETUID="${2:?Provide <NETUID>}"
    "${BTCLI}" --network "${NETWORK}" hparams check-start --netuid "${NETUID}"
    "${BTCLI}" --network "${NETWORK}" hparams start --netuid "${NETUID}" --wallet "${OWNER_WALLET}"
    ;;
  register-neurons)
    NETUID="${2:?Provide <NETUID>}"
    "${BTCLI}" --network "${NETWORK}" subnet register --netuid "${NETUID}" --wallet "${VALIDATOR_WALLET}" --wallet-hotkey default
    "${BTCLI}" --network "${NETWORK}" subnet register --netuid "${NETUID}" --wallet "${MINER_WALLET}" --wallet-hotkey default
    ;;
  serve-miner)
    NETUID="${2:?Provide <NETUID>}"
    IP="${3:?Provide public <IP>}"
    PORT="${4:?Provide <PORT>}"
    "${BTCLI}" --network "${NETWORK}" tx serve-axon \
      --netuid "${NETUID}" --ip "${IP}" --port "${PORT}" --protocol 4 \
      --wallet "${MINER_WALLET}" --wallet-hotkey default
    ;;
  inspect)
    NETUID="${2:?Provide <NETUID>}"
    "${BTCLI}" --network "${NETWORK}" subnet show "${NETUID}"
    "${BTCLI}" --network "${NETWORK}" subnet metagraph "${NETUID}"
    ;;
  *)
    usage
    ;;
esac
