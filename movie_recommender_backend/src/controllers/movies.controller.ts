import { Request, Response } from "express";
import { IMovie, MovieModel } from "../schemas/Movie";
import { aiQueue, AI_JOB_OPTIONS } from "../services/queue";
import { ITimestamp } from "../schemas/Timestamp";
import { searchService } from "../services/search";
import { fetchPosterByImdbId } from "../services/tmdb";

// --- CREATE ---
export const createMovie = async (req: Request, res: Response) => {
  try {
    // 1. Explicitly type the body
    const movieData: IMovie = req.body;

    // 2. Fetch poster from TMDB if imdbId is provided
    if (movieData.imdbId && !movieData.posterUrl) {
      const posterUrl = await fetchPosterByImdbId(movieData.imdbId);
      if (posterUrl) movieData.posterUrl = posterUrl;
    }

    // 3. Create and Save (Mongoose validates all 'required' fields and types here)
    const newMovie = await MovieModel.create(movieData);
    searchService
      .addMovie(newMovie)
      .catch((err) => console.error("Search Indexing Error:", err));

    return res.status(201).json(newMovie);
  } catch (error: any) {
    // 3. Handle Validation Errors (e.g., missing title, wrong enum value)
    if (error.name === "ValidationError") {
      return res.status(400).json({
        message: "Validation Error",
      });
    }
    return res
      .status(500)
      .json({ message: "Internal Server Error" });
  }
};

export const searchMovies = async (req: Request, res: Response) => {
  try {
    const { q } = req.query;

    if (!q || typeof q !== 'string') {
      return res.status(400).json({ message: "Query 'q' is required" });
    }

    // 1. Get Lightweight Results (ID + Title + Poster)
    const hits = await searchService.search(q);

    // 2. Return immediately (No DB Query!)
    return res.status(200).json(hits);
  } catch (error: any) {
    return res.status(500).json({ message: "Search failed" });
  }
};

// --- READ ALL (paginated) ---
export const getMovies = async (req: Request, res: Response) => {
  try {
    const page = Math.max(1, parseInt(req.query.page as string) || 1);
    const limit = Math.min(100, Math.max(1, parseInt(req.query.limit as string) || 20));
    const skip = (page - 1) * limit;

    const [movies, total] = await Promise.all([
      MovieModel.find().sort({ createdAt: -1 }).skip(skip).limit(limit),
      MovieModel.countDocuments(),
    ]);

    return res.status(200).json({
      data: movies,
      pagination: { page, limit, total, totalPages: Math.ceil(total / limit) },
    });
  } catch (error: any) {
    return res
      .status(500)
      .json({ message: "Error fetching movies" });
  }
};

// --- UPDATE ---
export const updateMovie = async (req: Request, res: Response) => {
  try {
    const { id } = req.params;
    const updateData: Partial<IMovie> = req.body;

    // { new: true } returns the updated document
    // { runValidators: true } ensures updates also respect schema rules (e.g. min/max)
    const updatedMovie = await MovieModel.findByIdAndUpdate(id, updateData, {
      new: true,
      runValidators: true,
    });

    if (!updatedMovie) {
      return res.status(404).json({ message: "Movie not found" });
    }

    return res.status(200).json(updatedMovie);
  } catch (error: any) {
    if (error.name === "ValidationError") {
      return res
        .status(400)
        .json({ message: "Validation Error", errors: error.errors });
    }
    return res
      .status(500)
      .json({ message: "Error updating movie" });
  }
};

// --- DELETE ---
export const deleteMovie = async (req: Request, res: Response) => {
  try {
    const { id } = req.params;
    const deletedMovie = await MovieModel.findByIdAndDelete(id);

    if (!deletedMovie) {
      return res.status(404).json({ message: "Movie not found" });
    }

    return res.status(200).json({ message: "Movie deleted successfully" });
  } catch (error: any) {
    return res
      .status(500)
      .json({ message: "Error deleting movie" });
  }
};

export const addTimestamp = async (req: Request, res: Response) => {
  try {
    const { id } = req.params;
    // Explicitly cast body to ITimestamp to ensure types
    const newTimestamp: ITimestamp = req.body;

    // 1. Basic Validation: Start < End
    // (Ideally, handle this in Joi/Zod, but we do it here for safety)
    if (newTimestamp.end <= newTimestamp.start) {
      return res
        .status(400)
        .json({ message: "End time must be greater than start time." });
    }

    // 2. CHECK OVERLAPS
    // Logic: Find a movie with THIS id, that ALREADY has a timestamp where:
    // A. The category is the same
    // B. The existing start time is BEFORE the new end time
    // C. The existing end time is AFTER the new start time
    const overlap = await MovieModel.findOne({
      _id: id,
      timestamps: {
        $elemMatch: {
          category: newTimestamp.category,
          start: { $lt: newTimestamp.end },
          end: { $gt: newTimestamp.start },
        },
      },
    });

    if (overlap) {
      // Optional: find the specific timestamp that overlapped to show the user
      const conflictingTimestamp = overlap.timestamps.find(
        (t) =>
          t.category === newTimestamp.category &&
          t.start < newTimestamp.end &&
          t.end > newTimestamp.start
      );

      return res.status(409).json({
        message:
          "This timestamp overlaps with an existing one in the same category.",
        conflict: conflictingTimestamp, // Helpful for the UI to highlight the issue
      });
    }

    // 3. If no overlap, Push the new timestamp
    const updatedMovie = await MovieModel.findByIdAndUpdate(
      id,
      { $push: { timestamps: newTimestamp } },
      { new: true, runValidators: true }
    );

    if (!updatedMovie) {
      return res.status(404).json({ message: "Movie not found" });
    }

    return res.status(200).json(updatedMovie);
  } catch (error: any) {
    if (error.name === "ValidationError") {
      return res
        .status(400)
        .json({ message: "Validation Error", errors: error.errors });
    }
    return res
      .status(500)
      .json({ message: "Internal Server Error" });
  }
};

export const addTimestamp2 = async (req: Request, res: Response) => {
  const { id } = req.params;
  const { start, end, category } = req.body; // + other fields

  try {
    // ATOMIC OPERATION
    // We search for a Movie that has this ID...
    // AND does NOT have a conflicting timestamp
    const updatedMovie = await MovieModel.findOneAndUpdate(
      {
        _id: id,
        // The "Guard Clause":
        // Ensure NO element in 'timestamps' matches the overlap criteria
        timestamps: {
          $not: {
            $elemMatch: {
              category: category,
              start: { $lt: end },
              end: { $gt: start },
            },
          },
        },
      },
      {
        $push: { timestamps: req.body },
      },
      { new: true, runValidators: true }
    );

    // If updatedMovie is null, it means either:
    // 1. Movie ID doesn't exist
    // 2. OR The Guard Clause failed (Overlap exists)
    if (!updatedMovie) {
      // We need to figure out WHICH one it was to give the right error.
      // We do a quick check (only if the update failed)
      const exists = await MovieModel.findById(id);

      if (!exists) {
        return res.status(404).json({ message: "Movie not found" });
      } else {
        return res
          .status(409)
          .json({ message: "Timestamp overlaps with existing entry." });
      }
    }

    return res.status(200).json(updatedMovie);
  } catch (error: any) {
    if (error.name === "ValidationError") {
      return res
        .status(400)
        .json({ message: "Validation Error", errors: error.errors });
    }
    return res
      .status(500)
      .json({ message: "Internal Server Error" });
  }
};

export const getMovieById = async (req: Request, res: Response) => {
  try {
    const { id } = req.params;
    const movie = await MovieModel.findById(id);

    if (!movie) {
      return res.status(404).json({ message: "Movie not found" });
    }

    // AI FLOW: Check if we need to lazy-load timestamps
    if (movie.timestamps.length === 0 && movie.processingStatus === "IDLE" && movie.imdbId) {
      // 1. Prevent double-queueing
      movie.processingStatus = "QUEUED";
      await movie.save();

      // 2. Offload to Queue
      await aiQueue.add("generate-timestamps", {
        movieId: movie._id,
        movieTitle: movie.title,
        imdbId: movie.imdbId,
      }, AI_JOB_OPTIONS);

      // 3. Return with status message
      return res.status(200).json({
        ...movie.toObject(),
        timestamps: [], // Explicitly empty
        message: "Timestamps are currently being generated by AI.",
      });
    }

    return res.status(200).json(movie);
  } catch (error: any) {
    return res
      .status(500)
      .json({ message: "Error fetching movie" });
  }
};

// --- DIRECT ADD (Admin/System/AI use only) ---
// Utilizes the "Atomic One-Shot" logic we analyzed
export const addTimestampDirect = async (req: Request, res: Response) => {
  const { id } = req.params;
  const { start, end, category } = req.body;

  try {
    // 1. Validate payload basics (since we use findOneAndUpdate, pre-save hooks might be skipped)
    if (end <= start) {
      return res
        .status(400)
        .json({ message: "End time must be greater than start time." });
    }

    // 2. ATOMIC OPERATION
    // Find movie + Check Overlap + Update in one go
    const updatedMovie = await MovieModel.findOneAndUpdate(
      {
        _id: id,
        timestamps: {
          $not: {
            $elemMatch: {
              category: category,
              start: { $lt: end },
              end: { $gt: start },
            },
          },
        },
      },
      {
        $push: { timestamps: req.body },
      },
      { new: true, runValidators: true }
    );

    // 3. Handle Failure (Either 404 or 409)
    if (!updatedMovie) {
      const exists = await MovieModel.findById(id);
      if (!exists) {
        return res.status(404).json({ message: "Movie not found" });
      } else {
        return res
          .status(409)
          .json({ message: "Timestamp overlaps with existing entry." });
      }
    }

    return res.status(200).json(updatedMovie);
  } catch (error: any) {
    if (error.name === "ValidationError") {
      return res
        .status(400)
        .json({ message: "Validation Error", errors: error.errors });
    }
    return res
      .status(500)
      .json({ message: "Internal Server Error" });
  }
};
