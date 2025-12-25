import dotenv from "dotenv";
dotenv.config();

import { LlmRequest, BaseTool } from '@google/adk';
import { GroqModel } from './groq_ex';

async function main() {
  console.log("Initializing GroqModel...");
  const groqLlama = new GroqModel(process.env.GROQ_API_KEY!);

  console.log("Constructing LLM request...");
  const request: LlmRequest = {
    contents: [{
      role: 'user',
      parts: [{ text: "Hello, who are you?" }]
    }],
    liveConnectConfig: {}, // Correctly initialized to an empty object
    toolsDict: {},        // Correctly initialized to an empty object
  };

  console.log("Sending request to LLM...");
  const stream = groqLlama.generateContentAsync(request);

  console.log("LLM Response:");
  for await (const chunk of stream) {
    // The chunk is the object returned from generateContent in groq_ex.ts
    // We need to extract the text from the first candidate.
    if (chunk.candidates && chunk.candidates.length > 0) {
      const candidate = chunk.candidates[0];
      if (candidate.content && candidate.content.parts && candidate.content.parts.length > 0) {
        process.stdout.write(candidate.content.parts[0].text);
      }
    }
  }
  process.stdout.write('\n');
}

main();