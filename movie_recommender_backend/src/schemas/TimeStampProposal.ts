import mongoose, { Schema, Document } from 'mongoose';
import { ITimestamp } from './Timestamp';

export interface ITimestampProposal extends Document {
  movieId: mongoose.Types.ObjectId;
  userId: mongoose.Types.ObjectId; // User who suggested it
  data: ITimestamp; // The actual timestamp payload
  votes: number;
  voters: mongoose.Types.ObjectId[]; // Prevent double voting
  status: 'PENDING' | 'APPROVED' | 'REJECTED';
}

const ProposalSchema = new Schema<ITimestampProposal>({
  movieId: { type: Schema.Types.ObjectId, ref: 'Movie', required: true },
  userId: { type: Schema.Types.ObjectId, ref: 'User', required: true },
  data: { 
    type: Object, // Stores the raw ITimestamp object
    required: true 
  }, 
  votes: { type: Number, default: 0 },
  voters: [{ type: Schema.Types.ObjectId, ref: 'User' }],
  status: { 
    type: String, 
    enum: ['PENDING', 'APPROVED', 'REJECTED'], 
    default: 'PENDING' 
  }
}, { timestamps: true });

// Indexes for common query patterns
ProposalSchema.index({ movieId: 1, status: 1 });
ProposalSchema.index({ userId: 1 });

export const ProposalModel = mongoose.model<ITimestampProposal>('TimestampProposal', ProposalSchema);