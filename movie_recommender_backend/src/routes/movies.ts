import { Router } from 'express';
import {
  createMovie,
  getMovies,
  getMovieById,
  updateMovie,
  deleteMovie,
  addTimestamp,
  searchMovies
} from '../controllers/movies.controller';
import { validate } from '../middleware/validate';
import { createMovieSchema, updateMovieSchema, addTimestampSchema } from '../schemas/validation';

const moviesRouter = Router();

// Base path: /api/movies (defined in app.ts)

// POST /api/movies - Create a new movie
moviesRouter.post('/', validate(createMovieSchema), createMovie);

// GET /api/movies - Get all movies
moviesRouter.get('/', getMovies);

moviesRouter.get("/search", searchMovies)

// GET /api/movies/:id - Get a single movie
moviesRouter.get('/:id', getMovieById);

// PUT /api/movies/:id - Update a movie
moviesRouter.put('/:id', validate(updateMovieSchema), updateMovie);

// DELETE /api/movies/:id - Delete a movie
moviesRouter.delete('/:id', deleteMovie);

moviesRouter.post("/:id/timestamps", validate(addTimestampSchema), addTimestamp);


export default moviesRouter;