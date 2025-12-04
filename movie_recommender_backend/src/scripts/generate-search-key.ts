import { MeiliSearch } from 'meilisearch';
import dotenv from 'dotenv';

dotenv.config();

const MEILI_HOST = process.env.MEILI_HOST || 'localhost';
const MEILI_PORT = process.env.MEILI_PORT || '7700';
const MEILI_MASTER_KEY = process.env.MEILI_MASTER_KEY;

if (!MEILI_MASTER_KEY) {
  console.error('❌ MEILI_MASTER_KEY is not set in .env file');
  process.exit(1);
}

const MEILI_URL = `http://${MEILI_HOST}:${MEILI_PORT}`;

async function generateSearchKey() {
  try {
    console.log(`🔗 Connecting to MeiliSearch at ${MEILI_URL}...`);
    
    const client = new MeiliSearch({
      host: MEILI_URL,
      apiKey: MEILI_MASTER_KEY,
    });

    // Verify connection
    const health = await client.health();
    console.log('✅ Connected to MeiliSearch:', health);

    // Create a public search-only API key
    console.log('\n🔑 Generating public search-only API key...');
    
    const key = await client.createKey({
      description: 'Public search-only key for frontend',
      actions: ['search'], // Only allow search action
      indexes: ['movies'], // Only allow searching the movies index
      expiresAt: null, // Never expires
    });

    console.log('\n✅ Public API Key Generated Successfully!\n');
    console.log('━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━');
    console.log('📝 Copy this key to your frontend .env file:\n');
    console.log(`VITE_MEILISEARCH_API_KEY=${key.key}`);
    console.log('━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n');
    
    console.log('🔒 Key Details:');
    console.log(`   - UID: ${key.uid}`);
    console.log(`   - Description: ${key.description}`);
    console.log(`   - Actions: ${key.actions.join(', ')}`);
    console.log(`   - Indexes: ${key.indexes.join(', ')}`);
    console.log(`   - Expires: ${key.expiresAt || 'Never'}`);
    console.log(`   - Created: ${key.createdAt}`);
    console.log('\n💡 This key can only search the movies index and cannot modify data.\n');

  } catch (error: any) {
    console.error('❌ Error generating key:', error.message);
    if (error.code === 'invalid_api_key') {
      console.error('\n💡 Make sure MEILI_MASTER_KEY in .env matches the key used when starting MeiliSearch');
    }
    process.exit(1);
  }
}

generateSearchKey();
