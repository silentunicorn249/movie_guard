import "dotenv/config";
import mongoose from "mongoose";
import { MovieModel } from "../schemas/Movie";
import { searchService } from "../services/search";

const demoMovie = {
  title: "Movie Guard Demo",
  director: "Demo Director",
  releaseDate: new Date("2024-01-01"),
  genres: ["Adventure"],
  isAvailable: true,
  timestamps: [{
    start: 30,
    end: 45,
    category: "VIOLENCE",
    description: "A chase in the demo footage ends in a brief scuffle.",
    spoiler: false,
  }],
};

async function seedDemo() {
  const {
    MONGO_HOST = "localhost",
    MONGO_PORT = "27017",
    MONGO_DB_NAME = "movie_db",
    MONGO_USERNAME,
    MONGO_PASSWORD,
  } = process.env;

  const credentials = MONGO_USERNAME && MONGO_PASSWORD
    ? `${encodeURIComponent(MONGO_USERNAME)}:${encodeURIComponent(MONGO_PASSWORD)}@`
    : "";
  const authSource = credentials ? "?authSource=admin" : "";

  try {
    await mongoose.connect(
      `mongodb://${credentials}${MONGO_HOST}:${MONGO_PORT}/${MONGO_DB_NAME}${authSource}`
    );
    await MovieModel.init();
    const movie = await MovieModel.findOneAndUpdate(
      { title: demoMovie.title },
      { $setOnInsert: demoMovie },
      { upsert: true, new: true, runValidators: true }
    );

    await searchService.addMovie(movie);
    console.log(`Demo movie ready. Search for "${movie.title}".`);
  } finally {
    await mongoose.disconnect();
  }
}

seedDemo().catch((error) => {
  console.error("Could not seed the demo movie:", error.message);
  process.exitCode = 1;
});
