jest.mock('../src/models/GenerationResult', () => ({
  __esModule: true,
  default: {
    findById: jest.fn(),
    updateOne: jest.fn(),
  },
}));

jest.mock('../src/services/aiServiceClient', () => {
  const actual = jest.requireActual('../src/services/aiServiceClient');
  return {
    ...actual,
    generateWithAIService: jest.fn(),
  };
});

import { Job, UnrecoverableError } from 'bullmq';
import GenerationResult from '../src/models/GenerationResult';
import {
  AIServiceError,
  generateWithAIService,
} from '../src/services/aiServiceClient';
import { GenerationJobData } from '../src/queues/generationTypes';
import { processGenerationJob } from '../src/worker/generationWorker';

const generationModel = GenerationResult as unknown as {
  findById: jest.Mock;
  updateOne: jest.Mock;
};
const generateWithAI = generateWithAIService as jest.Mock;
const generationId = '507f1f77bcf86cd799439013';

function mockJob(
  attemptsMade = 0,
  attempts = 3,
): Job<GenerationJobData> {
  return {
    data: { generationId },
    attemptsMade,
    opts: { attempts },
  } as unknown as Job<GenerationJobData>;
}

function setGeneration(status = 'queued') {
  const generation = {
    id: generationId,
    _id: generationId,
    type: 'code-documentation',
    sourceContent: 'def add(a, b): return a + b',
    status,
    language: 'python',
    documentationStyle: 'overview',
    fileName: 'math.py',
  };
  generationModel.findById.mockReturnValue({
    select: jest.fn().mockResolvedValue(generation),
  });
  generationModel.updateOne.mockResolvedValue({ matchedCount: 1 });
  return generation;
}

beforeEach(() => {
  generateWithAI.mockReset();
  generationModel.findById.mockReset();
  generationModel.updateOne.mockReset();
});

afterEach(() => {
  jest.restoreAllMocks();
});

describe('generation worker', () => {
  it('calls the AI service and persists normalized documents on success', async () => {
    const generation = setGeneration();
    const documents = {
      profile: { language: 'python' },
      technicalDocumentation: {
        generated_text: 'overview',
        provider: 'groq',
        model: 'mock-model',
        latency_ms: 10,
      },
    };
    generateWithAI.mockResolvedValue(documents);

    const result = await processGenerationJob(mockJob());

    expect(generationModel.findById).toHaveBeenCalledWith(generationId);
    expect(generationModel.findById.mock.results[0].value.select)
      .toHaveBeenCalledWith('+sourceContent');
    expect(generateWithAI).toHaveBeenCalledWith(generation);
    expect(generationModel.updateOne).toHaveBeenNthCalledWith(
      2,
      { _id: generationId, status: { $ne: 'completed' } },
      {
        $set: {
          status: 'completed',
          result: documents,
          error: null,
        },
      },
    );
    expect(result).toEqual({ generationId });
  });

  it('does not call the AI service or create a second result on redelivery', async () => {
    setGeneration('completed');

    await expect(processGenerationJob(mockJob())).resolves.toEqual({
      generationId,
    });

    expect(generateWithAI).not.toHaveBeenCalled();
    expect(generationModel.updateOne).not.toHaveBeenCalled();
  });

  it('retries temporary AI failures and marks the record failed after the limit', async () => {
    setGeneration();
    generateWithAI.mockRejectedValue(
      new AIServiceError(
        'AI_SERVICE_UNAVAILABLE',
        'The AI service is temporarily unavailable.',
        true,
      ),
    );

    await expect(processGenerationJob(mockJob(0, 3))).rejects.toThrow(
      'The AI service is temporarily unavailable.',
    );
    expect(generationModel.updateOne).toHaveBeenLastCalledWith(
      { _id: generationId, status: { $ne: 'completed' } },
      {
        $set: {
          status: 'queued',
          error: null,
        },
      },
    );

    await expect(processGenerationJob(mockJob(2, 3))).rejects.toBeInstanceOf(
      UnrecoverableError,
    );
    expect(generationModel.updateOne).toHaveBeenLastCalledWith(
      { _id: generationId, status: { $ne: 'completed' } },
      {
        $set: {
          status: 'failed',
          error: {
            code: 'AI_SERVICE_UNAVAILABLE',
            message: 'The AI service is temporarily unavailable.',
          },
        },
      },
    );
  });

  it('does not retry permanent AI service rejections', async () => {
    setGeneration();
    generateWithAI.mockRejectedValue(
      new AIServiceError(
        'AI_SERVICE_REJECTED',
        'The AI service could not process this generation request.',
        false,
      ),
    );

    await expect(processGenerationJob(mockJob())).rejects.toBeInstanceOf(
      UnrecoverableError,
    );
    expect(generationModel.updateOne).toHaveBeenLastCalledWith(
      { _id: generationId, status: { $ne: 'completed' } },
      {
        $set: {
          status: 'failed',
          error: {
            code: 'AI_SERVICE_REJECTED',
            message: 'The AI service could not process this generation request.',
          },
        },
      },
    );
  });

  it('fails output-size violations without retrying the BullMQ job', async () => {
    setGeneration();
    generateWithAI.mockRejectedValue(
      new AIServiceError(
        'AI_OUTPUT_SIZE_LIMIT_EXCEEDED',
        'The generated output exceeded the configured size limit.',
        false,
        422,
      ),
    );
    jest.spyOn(console, 'error').mockImplementation(() => {});

    await expect(processGenerationJob(mockJob(0, 3))).rejects.toBeInstanceOf(
      UnrecoverableError,
    );

    expect(generateWithAI).toHaveBeenCalledTimes(1);
    expect(generationModel.updateOne).toHaveBeenLastCalledWith(
      { _id: generationId, status: { $ne: 'completed' } },
      {
        $set: {
          status: 'failed',
          error: {
            code: 'AI_OUTPUT_SIZE_LIMIT_EXCEEDED',
            message: 'The generated output exceeded the configured size limit.',
          },
        },
      },
    );
  });

  it('fails deterministic incomplete generations without retrying the job', async () => {
    setGeneration();
    generateWithAI.mockRejectedValue(
      new AIServiceError(
        'AI_GENERATION_INCOMPLETE',
        'The AI service returned an incomplete response.',
        false,
        502,
      ),
    );
    jest.spyOn(console, 'error').mockImplementation(() => {});

    await expect(processGenerationJob(mockJob(0, 3))).rejects.toBeInstanceOf(
      UnrecoverableError,
    );

    expect(generateWithAI).toHaveBeenCalledTimes(1);
    expect(generationModel.updateOne).toHaveBeenLastCalledWith(
      { _id: generationId, status: { $ne: 'completed' } },
      {
        $set: {
          status: 'failed',
          error: {
            code: 'AI_GENERATION_INCOMPLETE',
            message: 'The AI service returned an incomplete response.',
          },
        },
      },
    );
  });

  it('logs the sanitized AI error code and HTTP status', async () => {
    setGeneration();
    generateWithAI.mockRejectedValue(
      new AIServiceError(
        'AI_SERVICE_UNAVAILABLE',
        'The AI service is temporarily unavailable.',
        true,
        502,
      ),
    );
    const errorLog = jest.spyOn(console, 'error').mockImplementation(() => {});

    await expect(processGenerationJob(mockJob())).rejects.toThrow(
      'The AI service is temporarily unavailable.',
    );

    expect(errorLog).toHaveBeenCalledWith(
      expect.stringContaining('"errorCode":"AI_SERVICE_UNAVAILABLE"'),
    );
    expect(errorLog).toHaveBeenCalledWith(
      expect.stringContaining('"exceptionClass":"AIServiceError"'),
    );
    expect(errorLog).toHaveBeenCalledWith(
      expect.stringContaining('"httpStatus":502'),
    );
    expect(errorLog.mock.calls[0][0]).not.toContain('sourceContent');
  });
});
