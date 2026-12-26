import { Redis } from "@upstash/redis";

/**
 * Shared Upstash Redis client initialized from UPSTASH_REDIS_REST_URL
 * and UPSTASH_REDIS_REST_TOKEN environment variables.
 */
export const redis = Redis.fromEnv();
