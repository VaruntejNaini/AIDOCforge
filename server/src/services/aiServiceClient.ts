import axios from 'axios';
import CONFIG from '../config';
import { IGenerationResult } from '../models/GenerationResult';

export class AIServiceError extends Error {
  constructor(
    readonly code: string,
    message: string,
    readonly retryable: boolean,
    readonly httpStatus?: number,
  ) {
    super(message);
    this.name = 'AIServiceError';
  }
}

interface NormalizedGeneration {
  generated_text: string;
  provider: string;
  model: string;
  latency_ms: number;
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value);
}

function isNormalizedGeneration(
  value: unknown,
): value is NormalizedGeneration {
  return (
    isRecord(value) &&
    typeof value.generated_text === 'string' &&
    typeof value.provider === 'string' &&
    typeof value.model === 'string' &&
    typeof value.latency_ms === 'number'
  );
}

function validateDataDictionaryResponse(
  value: unknown,
): Record<string, unknown> {
  if (
    !isRecord(value) ||
    !isRecord(value.profile) ||
    !isNormalizedGeneration(value.data_dictionary)
  ) {
    throw new AIServiceError(
      'AI_SERVICE_INVALID_RESPONSE',
      'The AI service returned an invalid generation response.',
      false,
    );
  }
  return {
    profile: value.profile,
    dataDictionary: value.data_dictionary,
  };
}

function validateEvidenceCoverage(value: unknown): boolean {
  if (
    !isRecord(value) ||
    value.complete !== true ||
    !Array.isArray(value.expected_chunk_ids) ||
    !Array.isArray(value.covered_chunk_ids) ||
    !Array.isArray(value.missing_chunk_ids) ||
    value.expected_chunk_ids.some((id) => typeof id !== 'string') ||
    value.covered_chunk_ids.some((id) => typeof id !== 'string') ||
    value.missing_chunk_ids.length !== 0
  ) {
    return false;
  }

  const expected = value.expected_chunk_ids as string[];
  const covered = value.covered_chunk_ids as string[];
  const coveredSet = new Set(covered);
  return (
    expected.length === covered.length &&
    new Set(expected).size === expected.length &&
    coveredSet.size === covered.length &&
    expected.every((id) => coveredSet.has(id))
  );
}

function validateCodeDocumentationResponse(
  value: unknown,
): Record<string, unknown> {
  if (
    !isRecord(value) ||
    !isRecord(value.profile) ||
    !isNormalizedGeneration(value.technical_documentation) ||
    !isNormalizedGeneration(value.technical_specification) ||
    !isNormalizedGeneration(value.runbook) ||
    !isNormalizedGeneration(value.result) ||
    !validateEvidenceCoverage(value.evidence_coverage)
  ) {
    throw new AIServiceError(
      'AI_SERVICE_INVALID_RESPONSE',
      'The AI service returned an invalid or incomplete documentation response.',
      false,
    );
  }
  return {
    profile: value.profile,
    technicalDocumentation: value.technical_documentation,
    technicalSpecification: value.technical_specification,
    runbook: value.runbook,
    evidenceCoverage: value.evidence_coverage,
  };
}

function mapRequestError(error: unknown): AIServiceError {
  if (!axios.isAxiosError(error)) {
    return new AIServiceError(
      'AI_SERVICE_FAILURE',
      'The AI service request could not be completed.',
      true,
    );
  }

  const status = error.response?.status;
  if (error.code === 'ECONNABORTED' || error.code === 'ETIMEDOUT') {
    return new AIServiceError(
      'AI_SERVICE_TIMEOUT',
      'The AI service request timed out.',
      true,
      status,
    );
  }
  if (
    error.response?.headers?.['x-docforge-error-code'] ===
    'AI_GENERATION_INCOMPLETE'
  ) {
    return new AIServiceError(
      'AI_GENERATION_INCOMPLETE',
      'The AI service returned an incomplete response.',
      false,
      status,
    );
  }
  if (
    error.response?.headers?.['x-docforge-error-code'] ===
    'AI_OUTPUT_SIZE_LIMIT_EXCEEDED'
  ) {
    return new AIServiceError(
      'AI_OUTPUT_SIZE_LIMIT_EXCEEDED',
      'The generated output exceeded the configured size limit.',
      false,
      status,
    );
  }
  if (status === 429 || (typeof status === 'number' && status >= 500)) {
    return new AIServiceError(
      'AI_SERVICE_UNAVAILABLE',
      'The AI service is temporarily unavailable.',
      true,
      status,
    );
  }
  if (typeof status === 'number') {
    return new AIServiceError(
      'AI_SERVICE_REJECTED',
      'The AI service could not process this generation request.',
      false,
      status,
    );
  }
  return new AIServiceError(
    'AI_SERVICE_UNAVAILABLE',
    'The AI service is temporarily unavailable.',
    true,
    status,
  );
}

export async function generateWithAIService(
  generation: Pick<
    IGenerationResult,
    'type' | 'sourceContent' | 'language' | 'documentationStyle' | 'fileName'
  >,
): Promise<Record<string, unknown>> {
  const baseUrl = CONFIG.AI_SERVICE_URL;

  try {
    if (generation.type === 'data-dictionary') {
      const response = await axios.post<unknown>(
        `${baseUrl}/api/v1/generate/data-dictionary`,
        { csv_content: generation.sourceContent },
        { timeout: CONFIG.AI_SERVICE_TIMEOUT_MS },
      );
      return validateDataDictionaryResponse(response.data);
    }

    const response = await axios.post<unknown>(
      `${baseUrl}/api/v1/generate/code-documentation`,
      {
        source_code: generation.sourceContent,
        language: generation.language,
        documentation_style: generation.documentationStyle,
        file_name: generation.fileName,
      },
      { timeout: CONFIG.AI_SERVICE_TIMEOUT_MS },
    );
    return validateCodeDocumentationResponse(response.data);
  } catch (error) {
    if (error instanceof AIServiceError) {
      throw error;
    }
    throw mapRequestError(error);
  }
}
