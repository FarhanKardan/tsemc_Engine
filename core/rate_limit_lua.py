"""Atomic token-bucket operations in Redis (shared across Celery workers and API)."""

RATE_LIMIT_KEY = "tsetmc:rate_limit"

# KEYS[1] = hash key
# ARGV[1] = now (unix seconds, float)
# ARGV[2] = max_items
# ARGV[3] = window_seconds
# ARGV[4] = consume_amount (0 = refill + read only)
# Returns {tokens, last_refill}
TOKEN_BUCKET_LUA = """
local key = KEYS[1]
local now = tonumber(ARGV[1])
local max_items = tonumber(ARGV[2])
local window = tonumber(ARGV[3])
local consume = tonumber(ARGV[4])

if max_items == nil or max_items <= 0 then
  max_items = 1
end
if window == nil or window <= 0 then
  window = 60
end
if consume == nil then
  consume = 0
end

local tokens = tonumber(redis.call('HGET', key, 'tokens'))
local last_refill = tonumber(redis.call('HGET', key, 'last_refill'))

if tokens == nil then
  tokens = max_items
  last_refill = now
end

local elapsed = now - last_refill
if elapsed > 0 then
  local refill_rate = max_items / window
  tokens = math.min(max_items, tokens + elapsed * refill_rate)
  last_refill = now
end

if consume > 0 then
  tokens = tokens - consume
  if tokens < 0 then
    tokens = 0
  end
end

redis.call('HSET', key, 'tokens', tokens, 'last_refill', last_refill)
return {tokens, last_refill}
"""
