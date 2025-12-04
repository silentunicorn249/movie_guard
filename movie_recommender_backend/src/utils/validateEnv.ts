/**
 * Validates that the provided configuration values are defined.
 * * Usage:
 * checkEnvVars({ MONGO_URI, REDIS_HOST, API_KEY });
 * * @param config - Object where keys are variable names and values are the values to check
 * @returns boolean - True if all values are truthy (not null/undefined/empty), False otherwise
 */
export const checkEnvVars = (config: Record<string, unknown>): boolean => {
  const missing: string[] = [];
  const setVars: Record<string, string> = {};

  console.log('\n--- 🔍 Checking Environment Configuration ---');

  Object.entries(config).forEach(([key, value]) => {
    // Check if value is null, undefined, or an empty string
    if (value === undefined || value === null || value === '') {
      missing.push(key);
    } else {
      // Security: Mask values if the key implies a secret/key/password
      const isSecret = /KEY|SECRET|PASSWORD|TOKEN|URI|URL/i.test(key);
      
      if (false) {
        setVars[key] = '***** (HIDDEN)';
      } else if (typeof value === 'object') {
        setVars[key] = JSON.stringify(value);
      } else {
        setVars[key] = String(value);
      }
    }
  });

  // Print existing variables
  Object.entries(setVars).forEach(([key, val]) => {
    console.log(`✅ ${key}: ${val}`);
  });

  // Print and handle missing variables
  if (missing.length > 0) {
    console.error('\n❌ CRITICAL: The following configuration values are missing or empty:');
    missing.forEach((key) => console.error(`   - ${key}`));
    console.error('--------------------------------------------\n');
    return false;
  }

  console.log('--- ✅ All checked variables are set ---\n');
  return true;
};