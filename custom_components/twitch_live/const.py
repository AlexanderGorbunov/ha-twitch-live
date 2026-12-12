"""Constants for Twitch Live."""

DOMAIN = "twitch_live"

CONF_URL = "url"
CONF_LOGIN = "login"
CONF_CLIENT_ID = "client_id"
CONF_SCAN_INTERVAL = "scan_interval"

# Публичный Client-ID веб-клиента Twitch (не секрет).
# Если Twitch его сменит — обновляется в настройках интеграции.
DEFAULT_CLIENT_ID = "kimne78kx3ncx6brgo4mv6wki5h1ko"

DEFAULT_SCAN_INTERVAL = 10  # минут
MIN_SCAN_INTERVAL = 1
MAX_SCAN_INTERVAL = 1440

GQL_URL = "https://gql.twitch.tv/gql"
USER_AGENT = "HomeAssistant-TwitchLive/1.0"

LOGIN_RE = r"^[A-Za-z0-9_]{3,25}$"

STREAM_QUERY = """
query($login: String!) {
  user(login: $login) {
    id
    login
    displayName
    stream {
      id
      type
      createdAt
      viewersCount
      game { id name }
      previewImageURL(width: 640, height: 360)
    }
    broadcastSettings { title }
  }
}
"""

USER_QUERY = """
query($login: String!) {
  user(login: $login) { id login displayName }
}
"""
