import axios, { AxiosError } from 'axios';
import { generateWithAIService } from '../src/services/aiServiceClient';
import CONFIG from '../src/config';

let post: jest.Mock;

const normalized = {
  generated_text: 'Generated output',
  provider: 'groq',
  model: 'configured-model',
  latency_ms: 12,
  token_usage: { prompt_tokens: 10, completion_tokens: 20, total_tokens: 30 },
  finish_reason: 'stop',
};

beforeEach(() => {
  post = jest.spyOn(axios, 'post') as jest.Mock;
  post.mockReset();
});

afterEach(() => {
  jest.restoreAllMocks();
});

describe('AI service client', () => {
  it('sends CSV generation to FastAPI with an explicit timeout', async () => {
    post.mockResolvedValue({
      data: {
        profile: { row_count: 2 },
        data_dictionary: normalized,
      },
    });

    const result = await generateWithAIService({
      type: 'data-dictionary',
      sourceContent: 'name\nAda\n',
    });

    expect(post).toHaveBeenCalledWith(
      `${CONFIG.AI_SERVICE_URL}/api/v1/generate/data-dictionary`,
      { csv_content: 'name\nAda\n' },
      { timeout: CONFIG.AI_SERVICE_TIMEOUT_MS },
    );
    expect(result).toEqual({
      profile: { row_count: 2 },
      dataDictionary: normalized,
    });
  });

  it('sends code content and verifies complete application evidence coverage', async () => {
    post.mockResolvedValue({
      data: {
        profile: { language: 'python' },
        technical_documentation: normalized,
        technical_specification: normalized,
        runbook: normalized,
        result: normalized,
        evidence_coverage: {
          expected_chunk_ids: ['chunk-1', 'chunk-2'],
          covered_chunk_ids: ['chunk-2', 'chunk-1'],
          missing_chunk_ids: [],
          complete: true,
        },
      },
    });

    const result = await generateWithAIService({
      type: 'code-documentation',
      sourceContent: 'print("hello")',
      language: 'python',
      documentationStyle: 'overview',
      fileName: 'hello.py',
    });

    expect(post).toHaveBeenCalledWith(
      `${CONFIG.AI_SERVICE_URL}/api/v1/generate/code-documentation`,
      {
        source_code: 'print("hello")',
        language: 'python',
        documentation_style: 'overview',
        file_name: 'hello.py',
      },
      { timeout: CONFIG.AI_SERVICE_TIMEOUT_MS },
    );
    expect(result).toHaveProperty('evidenceCoverage.complete', true);
  });

  it('rejects incomplete or duplicate evidence from FastAPI', async () => {
    post.mockResolvedValue({
      data: {
        profile: { language: 'python' },
        technical_documentation: normalized,
        technical_specification: normalized,
        runbook: normalized,
        result: normalized,
        evidence_coverage: {
          expected_chunk_ids: ['chunk-1', 'chunk-2'],
          covered_chunk_ids: ['chunk-1', 'chunk-1'],
          missing_chunk_ids: [],
          complete: true,
        },
      },
    });

    await expect(
      generateWithAIService({
        type: 'code-documentation',
        sourceContent: 'print("hello")',
      }),
    ).rejects.toMatchObject({
      code: 'AI_SERVICE_INVALID_RESPONSE',
      retryable: false,
    });
  });

  it('sanitizes timeouts and classifies them as retryable', async () => {
    post.mockRejectedValue(new AxiosError('secret request body', 'ECONNABORTED'));

    await expect(
      generateWithAIService({
        type: 'data-dictionary',
        sourceContent: 'name\nAda\n',
      }),
    ).rejects.toMatchObject({
      code: 'AI_SERVICE_TIMEOUT',
      message: 'The AI service request timed out.',
      retryable: true,
    });
  });

  it('treats client errors as permanent and never returns raw provider details', async () => {
    const error = new AxiosError('secret provider response');
    Object.defineProperty(error, 'response', {
      value: {
        status: 422,
        data: { detail: 'secret provider response' },
      },
    });
    post.mockRejectedValue(error);

    await expect(
      generateWithAIService({
        type: 'data-dictionary',
        sourceContent: 'name\nAda\n',
      }),
    ).rejects.toMatchObject({
      code: 'AI_SERVICE_REJECTED',
      message: 'The AI service could not process this generation request.',
      retryable: false,
      httpStatus: 422,
    });
  });

  it('retains the AI service HTTP status for server-side diagnostics', async () => {
    const error = new AxiosError('secret provider response');
    Object.defineProperty(error, 'response', {
      value: {
        status: 502,
        data: { detail: 'secret provider response' },
      },
    });
    post.mockRejectedValue(error);

    await expect(
      generateWithAIService({
        type: 'code-documentation',
        sourceContent: 'print("hello")',
      }),
    ).rejects.toMatchObject({
      code: 'AI_SERVICE_UNAVAILABLE',
      message: 'The AI service is temporarily unavailable.',
      retryable: true,
      httpStatus: 502,
    });
  });

  it('treats a marked incomplete generation response as terminal', async () => {
    const error = new AxiosError('sensitive provider response');
    Object.defineProperty(error, 'response', {
      value: {
        status: 502,
        headers: {
          'x-docforge-error-code': 'AI_GENERATION_INCOMPLETE',
        },
        data: { detail: 'sensitive provider response' },
      },
    });
    post.mockRejectedValue(error);

    await expect(
      generateWithAIService({
        type: 'code-documentation',
        sourceContent: 'print("hello")',
      }),
    ).rejects.toMatchObject({
      code: 'AI_GENERATION_INCOMPLETE',
      message: 'The AI service returned an incomplete response.',
      retryable: false,
      httpStatus: 502,
    });
  });

  it('treats a marked output-size violation as non-retryable', async () => {
    const error = new AxiosError('sensitive output details');
    Object.defineProperty(error, 'response', {
      value: {
        status: 422,
        headers: {
          'x-docforge-error-code': 'AI_OUTPUT_SIZE_LIMIT_EXCEEDED',
        },
        data: { detail: 'sensitive output details' },
      },
    });
    post.mockRejectedValue(error);

    await expect(
      generateWithAIService({
        type: 'data-dictionary',
        sourceContent: 'name\nAda\n',
      }),
    ).rejects.toMatchObject({
      code: 'AI_OUTPUT_SIZE_LIMIT_EXCEEDED',
      message: 'The generated output exceeded the configured size limit.',
      retryable: false,
      httpStatus: 422,
    });
  });
});
