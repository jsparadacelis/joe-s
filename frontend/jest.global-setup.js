// Pin the timezone of the whole Jest run (workers inherit it) so tests that depend on the
// browser-local calendar day (lib/today.ts) behave the same locally and in CI (UTC runners).
module.exports = async () => {
  process.env.TZ = 'Europe/Madrid'
}
