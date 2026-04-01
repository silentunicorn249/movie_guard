import { Request, Response } from 'express';
import mongoose from 'mongoose';
import { MovieModel } from '../schemas/Movie';
import { ProposalModel } from '../schemas/TimeStampProposal';

// 1. User submits a timestamp
export const submitProposal = async (req: Request, res: Response) => {
  try {
    const { id: movieId } = req.params;
    const { start, end, category, description, spoiler } = req.body;
    // const userId = req.user.id; // From Auth Middleware

    // Simple validation
    if (end <= start) return res.status(400).json({ message: 'Invalid time range' });

    const newProposal = await ProposalModel.create({
      movieId,
      userId: new mongoose.Types.ObjectId(), // Placeholder if no Auth
      data: { start, end, category, description, spoiler },
      status: 'PENDING'
    });

    return res.status(201).json(newProposal);
  } catch (error: any) {
    return res.status(500).json({ message: "Internal Server Error" });
  }
};

// 2. Reviewers vote
export const voteForProposal = async (req: Request, res: Response) => {
  const { proposalId } = req.params;
  // const userId = req.user.id;
  const userId = new mongoose.Types.ObjectId(); // Placeholder

  const session = await mongoose.startSession();
  session.startTransaction();

  try {
    // A. Increment vote
    const proposal = await ProposalModel.findOneAndUpdate(
      { _id: proposalId, status: 'PENDING' },
      { $inc: { votes: 1 }, $push: { voters: userId } },
      { new: true, session }
    );

    if (!proposal) {
      await session.abortTransaction();
      return res.status(400).json({ message: 'Proposal not found or already processed' });
    }

    // B. Check Threshold (3 Votes)
    if (proposal.votes >= 3) {
      
      // Try to merge into Movie (Atomic Check)
      const movieUpdate = await MovieModel.findOneAndUpdate(
        {
          _id: proposal.movieId,
          timestamps: {
            $not: {
              $elemMatch: {
                category: proposal.data.category,
                start: { $lt: proposal.data.end },
                end: { $gt: proposal.data.start },
              },
            },
          },
        },
        { $push: { timestamps: proposal.data } },
        { session, new: true }
      );

      if (!movieUpdate) {
        // If merge failed due to overlap that appeared during voting
        proposal.status = 'REJECTED';
        await proposal.save({ session });
        await session.commitTransaction();
        return res.status(409).json({ message: 'Proposal reached votes but conflicted with live data.' });
      }

      proposal.status = 'APPROVED';
      await proposal.save({ session });
      
      await session.commitTransaction();
      return res.status(200).json({ message: 'Approved and Merged!' });
    }

    await session.commitTransaction();
    return res.status(200).json({ message: 'Vote registered', votes: proposal.votes });

  } catch (error: any) {
    await session.abortTransaction();
    return res.status(500).json({ message: "Internal Server Error" });
  } finally {
    session.endSession();
  }
};