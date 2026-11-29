import { Document, Schema, Types, model } from 'mongoose';

export type GenerationType = 'data-dictionary' | 'code-documentation';
export type GenerationStatus =
  | 'queued'
  | 'processing'
  | 'completed'
  | 'failed';

export interface IGenerationResult extends Document {
  userId: Types.ObjectId;
  projectId: Types.ObjectId;
  type: GenerationType;
  sourceContent: string;
  language?: string;
  documentationStyle?: string;
  fileName?: string;
  status: GenerationStatus;
  attempts: number;
  result?: Record<string, unknown> | string;
  error?: {
    code: string;
    message: string;
  };
  createdAt: Date;
  updatedAt: Date;
}

const GenerationResultSchema = new Schema<IGenerationResult>(
  {
    userId: {
      type: Schema.Types.ObjectId,
      ref: 'User',
      required: true,
      index: true,
    },
    projectId: {
      type: Schema.Types.ObjectId,
      ref: 'Project',
      required: true,
      index: true,
    },
    type: {
      type: String,
      enum: ['data-dictionary', 'code-documentation'],
      required: true,
    },
    sourceContent: { type: String, required: true, select: false },
    language: { type: String },
    documentationStyle: { type: String },
    fileName: { type: String },
    status: {
      type: String,
      enum: ['queued', 'processing', 'completed', 'failed'],
      default: 'queued',
      required: true,
      index: true,
    },
    attempts: { type: Number, default: 0, min: 0 },
    result: { type: Schema.Types.Mixed },
    error: {
      code: { type: String },
      message: { type: String },
    },
  },
  { timestamps: true },
);

GenerationResultSchema.index({ userId: 1, createdAt: -1 });
GenerationResultSchema.index({ projectId: 1, createdAt: -1 });

export default model<IGenerationResult>(
  'GenerationResult',
  GenerationResultSchema,
);
