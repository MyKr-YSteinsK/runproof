import { openSeriesFile } from "./seriesKit";

export const exerciseSha256 = "e1616d6c32f8fcf90999ce411aa7e1d7a154b6463a777649e9e6a39b9710981d";

export async function loadExercise() {
  const { default: bytes } = await import("./seriesPractice.json?raw");
  // Only the line terminator of the checked-in exercise can change on Windows checkout.
  const file = new Blob([bytes.replace(/\r\n$/, "\n")], { type: "application/json" });
  return openSeriesFile(file, exerciseSha256);
}
