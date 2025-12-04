import { checkEnvVars } from "./validateEnv";

export const checkEnvVarsKiller = (config: Record<string, unknown>): void => {
    const isConfigValid = checkEnvVars(config);

if (!isConfigValid) {
  console.error('Aborting startup due to missing config.');
  process.exit(1);
}
}