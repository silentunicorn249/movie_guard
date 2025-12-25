import { BaseLlm, BaseLlmConnection, LlmRequest } from '@google/adk';
import Groq from 'groq-sdk';

export class GroqModel extends BaseLlm {
  async connect(llmRequest: LlmRequest): Promise<BaseLlmConnection> {
    throw new Error('Live connection is not supported for GroqModel.');
  }
  private client: Groq;
  public model: string;

  constructor(apiKey: string, modelName: string = "llama-3.3-70b-versatile") {
    super({ model: modelName }); // Pass model to parent
    this.client = new Groq({ apiKey });
    this.model = modelName;
  }

  // 3. History management (Passthrough)
  _maybe_append_user_content(llmRequest: LlmRequest): void {
    // This is where you might modify the request to add chat history.
    // For this example, we'll leave it as a no-op.
    return;
  }

  // 4. THE FIX: This must be an Async Generator (async *)
  // We'll only implement the non-streaming case for now.
  async *generateContentAsync(
    request: LlmRequest,
    stream: boolean = false
  ): AsyncGenerator<any, void, unknown> {
    // Generate the full response first
    const response = await this.generateContent(request);
    
    // Yield it (simulating a stream with 1 chunk)
    yield response;
  }

  // --- Main Logic ---
  async generateContent(request: LlmRequest): Promise<any> {
    // Extract Prompt
    const userMessage = request.contents
      .map((c) => {
        if (typeof c === 'string') {
          return c;
        }
        // Part is a union type, we only care about text part for now.
        return (c.parts || []).map((p: any) => p.text || '').join('\n');
      })
      .join('\n');

    // Extract System Instruction
    const systemInstruction = request.config?.systemInstruction;
    let systemMessage = 'You are a helpful assistant.';
    if (typeof systemInstruction === 'string') {
      systemMessage = systemInstruction;
    } else if (systemInstruction && 'parts' in systemInstruction && systemInstruction.parts) {
      systemMessage = systemInstruction.parts.map((p: any) => p.text || '').join('\n');
    }

    // Call Groq
    const completion = await this.client.chat.completions.create({
      messages: [
        { role: "system", content: systemMessage },
        { role: "user", content: userMessage }
      ],
      model: this.model,
    });

    const responseText = completion.choices[0]?.message?.content || "";

    // Return the specific shape ADK expects (as a plain data object)
    return {
      candidates: [{
        index: 0,
        content: {
          role: "model",
          parts: [{ text: responseText }]
        },
        finishReason: "STOP",
        safetyRatings: []
      }],
      usageMetadata: {
        promptTokenCount: completion.usage?.prompt_tokens || 0,
        candidatesTokenCount: completion.usage?.completion_tokens || 0,
        totalTokenCount: completion.usage?.total_tokens || 0,
      }
    };
  }
}