jest.mock('../src/models/Project', () => ({
  Project: {
    exists: jest.fn(),
  },
}));

jest.mock('../src/models/GenerationResult', () => ({
  __esModule: true,
  default: {
    create: jest.fn(),
    updateOne: jest.fn(),
    findOne: jest.fn(),
  },
}));

jest.mock('../src/queues/generationQueue', () => ({
  generationQueue: {
    add: jest.fn(),
  },
}));

import { app } from '../src/app';
import { Project } from '../src/models/Project';
import GenerationResult from '../src/models/GenerationResult';
import { generationQueue } from '../src/queues/generationQueue';
import { signJwt } from '../src/utils/jwt';

const request: any = require('supertest');
const projectModel = Project as unknown as { exists: jest.Mock };
const generationModel = GenerationResult as unknown as {
  create: jest.Mock;
  updateOne: jest.Mock;
  findOne: jest.Mock;
};
const queue = generationQueue as unknown as { add: jest.Mock };

const userId = '507f1f77bcf86cd799439011';
const projectId = '507f1f77bcf86cd799439012';
const generationId = '507f1f77bcf86cd799439013';
const authorization = `Bearer ${signJwt({ id: userId, email: 'user@example.test' })}`;
const content = 'name,score\nAda,10\n';

beforeEach(() => {
  projectModel.exists.mockResolvedValue({ _id: projectId });
  generationModel.create.mockResolvedValue({
    id: generationId,
    _id: generationId,
  });
  generationModel.updateOne.mockResolvedValue({ acknowledged: true });
  generationModel.findOne.mockResolvedValue(null);
  queue.add.mockResolvedValue({ id: generationId });
});

describe('generation API', () => {
  it('requires a valid authenticated user before accepting generation', async () => {
    const response = await request(app)
      .post('/api/generation')
      .send({
        projectId,
        type: 'data-dictionary',
        content,
      });

    expect(response.status).toBe(401);
    expect(projectModel.exists).not.toHaveBeenCalled();
  });

  it('rejects invalid JWTs before checking project ownership', async () => {
    const response = await request(app)
      .get(`/api/generation/${generationId}`)
      .set('Authorization', 'Bearer invalid-token');

    expect(response.status).toBe(401);
    expect(projectModel.exists).not.toHaveBeenCalled();
    expect(generationModel.findOne).not.toHaveBeenCalled();
  });

  it('validates request shape before database or queue work', async () => {
    const response = await request(app)
      .post('/api/generation')
      .set('Authorization', authorization)
      .send({
        projectId,
        type: 'data-dictionary',
        content: '',
      });

    expect(response.status).toBe(400);
    expect(response.body.errors[0]).toMatchObject({
      field: 'content',
    });
    expect(response.body.errors[0]).not.toHaveProperty('value');
    expect(projectModel.exists).not.toHaveBeenCalled();
  });

  it('rejects source content larger than the configured service limit', async () => {
    const response = await request(app)
      .post('/api/generation')
      .set('Authorization', authorization)
      .send({
        projectId,
        type: 'code-documentation',
        content: 'a'.repeat(2_000_001),
      });

    expect(response.status).toBe(400);
    expect(projectModel.exists).not.toHaveBeenCalled();
    expect(generationModel.create).not.toHaveBeenCalled();
  });

  it('checks project ownership before creating or enqueuing a generation', async () => {
    projectModel.exists.mockResolvedValue(null);

    const response = await request(app)
      .post('/api/generation')
      .set('Authorization', authorization)
      .send({
        projectId,
        type: 'data-dictionary',
        content,
      });

    expect(response.status).toBe(404);
    expect(projectModel.exists).toHaveBeenCalledWith({ _id: projectId, userId });
    expect(generationModel.create).not.toHaveBeenCalled();
    expect(queue.add).not.toHaveBeenCalled();
  });

  it('persists source in Mongo and enqueues only the generation ID', async () => {
    const response = await request(app)
      .post('/api/generation')
      .set('Authorization', authorization)
      .send({
        projectId,
        type: 'data-dictionary',
        content,
      });

    expect(response.status).toBe(202);
    expect(response.body).toEqual({
      generationId,
      jobId: generationId,
      status: 'queued',
    });
    expect(generationModel.create).toHaveBeenCalledWith(
      expect.objectContaining({
        userId,
        projectId,
        type: 'data-dictionary',
        sourceContent: content,
        status: 'queued',
      }),
    );
    expect(queue.add).toHaveBeenCalledWith(
      'generate',
      { generationId },
      expect.objectContaining({ jobId: generationId, attempts: 3 }),
    );
    expect(JSON.stringify(queue.add.mock.calls[0])).not.toContain(content);
  });

  it('persists a sanitized failure when Redis queue submission fails', async () => {
    queue.add.mockRejectedValue(
      new Error('redis://secret-host returned sensitive details'),
    );

    const response = await request(app)
      .post('/api/generation')
      .set('Authorization', authorization)
      .send({
        projectId,
        type: 'data-dictionary',
        content,
      });

    expect(response.status).toBe(503);
    expect(response.body.error).toEqual({
      code: 'QUEUE_UNAVAILABLE',
      message: 'The generation queue is temporarily unavailable.',
    });
    expect(JSON.stringify(response.body)).not.toContain('secret-host');
    expect(generationModel.updateOne).toHaveBeenCalledWith(
      { _id: generationId, status: 'queued' },
      expect.objectContaining({
        $set: expect.objectContaining({ status: 'failed' }),
      }),
    );
  });

  it('returns status and completed documents only to the owning user', async () => {
    const documents = {
      profile: { row_count: 1 },
      dataDictionary: {
        generated_text: 'dictionary',
        provider: 'groq',
        model: 'mock-model',
        latency_ms: 10,
      },
    };
    generationModel.findOne.mockResolvedValue({
      id: generationId,
      projectId,
      type: 'data-dictionary',
      status: 'completed',
      attempts: 1,
      createdAt: new Date('2025-01-01T00:00:00.000Z'),
      updatedAt: new Date('2025-01-01T00:01:00.000Z'),
      error: null,
      result: documents,
    });

    const response = await request(app)
      .get(`/api/generation/${generationId}`)
      .set('Authorization', authorization);

    expect(response.status).toBe(200);
    expect(response.body).toMatchObject({
      generationId,
      status: 'completed',
      documents,
      error: null,
    });
    expect(generationModel.findOne).toHaveBeenCalledWith({
      _id: generationId,
      userId,
    });
  });

  it('does not disclose results for another user generation', async () => {
    const response = await request(app)
      .get(`/api/generation/${generationId}/documents`)
      .set('Authorization', authorization);

    expect(response.status).toBe(404);
    expect(response.body).toEqual({ message: 'Generation not found.' });
    expect(generationModel.findOne).toHaveBeenCalledWith({
      _id: generationId,
      userId,
    });
  });

  it('does not return documents before generation completes', async () => {
    generationModel.findOne.mockResolvedValue({
      id: generationId,
      status: 'processing',
    });

    const response = await request(app)
      .get(`/api/generation/${generationId}/documents`)
      .set('Authorization', authorization);

    expect(response.status).toBe(409);
    expect(response.body).toMatchObject({
      generationId,
      status: 'processing',
    });
  });
});
