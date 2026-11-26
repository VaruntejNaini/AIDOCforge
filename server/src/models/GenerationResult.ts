import { Schema, model, Document } from 'mongoose';

export interface IGenerationResult extends Document {
  userId: Schema.Types.ObjectId;
  prompt: string;
  result: string;
  createdAt: Date;
  updatedAt: Date;
}

const GenerationResultSchema = new Schema<IGenerationResult>(
  {
    userId: { type: Schema.Types.ObjectId, ref: 'User', required: true },
    prompt: { type: String, required: true },
    result: { type: String, required: true },
  },
  { timestamps: true }
);

export default model<IGenerationResult>('GenerationResult', GenerationResultSchema);
