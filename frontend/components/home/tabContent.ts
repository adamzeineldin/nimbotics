export type AppTabPoint = { readonly title: string; readonly body: string };
export type AppTab = {
  readonly id: string; readonly label: string; readonly title: string; readonly body: string;
  readonly points: readonly AppTabPoint[];
};

const ON_YOUR_MAC: AppTabPoint = { title: "On your Mac", body: "Every simulation runs on your own computer." };

/** The four things the app can do with a task, in the order the Lab offers them. Every line describes built behaviour. */
export const APP_TABS: readonly AppTab[] = [
  {
    id: "replay", label: "Replay", title: "Replay what a robot already knows",
    body: "If the robot has a saved skill for the task, the app says so and plays back the recorded run. Nothing is retrained.",
    points: [
      { title: "Found by rules", body: "The match comes from saved skills by fixed rules, with no AI call." },
      { title: "The recorded run", body: "You watch the run that earned the skill, not a new attempt." },
      { title: "Room to improve", body: "Try to better it with another robot's skill of the same task." },
      ON_YOUR_MAC,
    ],
  },
  {
    id: "adapt", label: "Adapt", title: "Adapt a skill another robot has",
    body: "When the task is new to this robot but another one knows it, the skill is handed over and this robot works out its own motion.",
    points: [
      { title: "Geometry, not joint angles", body: "The robot gets the task's geometry and the route, never another robot's joint angles." },
      { title: "Its own motion", body: "Each robot solves the motion for its own body." },
      { title: "Physics decides", body: "The adapted skill is saved only if it passes the physics test." },
      { title: "Side by side", body: "The result is compared with the skill it started from." },
    ],
  },
  {
    id: "learn", label: "Learn", title: "Learn a task no robot knows",
    body: "Say what you want in plain words. The robot tries routes in the physics simulator and keeps the best one that passes.",
    points: [
      { title: "Library first", body: "Saved skills are checked by fixed rules before anything runs." },
      { title: "Physics decides", body: "A skill is saved only if it passes the physics test." },
      { title: "Failures stay failures", body: "A failed run is recorded and labelled failed, never saved as a skill." },
      ON_YOUR_MAC,
    ],
  },
  {
    id: "record", label: "Record", title: "Every run leaves a recording",
    body: "One sample per video frame of what the robot sensed and what it was told to do, kept as training data for robot models.",
    points: [
      { title: "What it sensed", body: "Joint positions and speeds, its sensors, and up to four camera clips." },
      { title: "What it was told", body: "The joint targets asked for and the commands sent to the motors." },
      { title: "Labelled honestly", body: "Each recording says it came from simulation and whether the run passed." },
      { title: "Physics untouched", body: "It records from a copy, so the run is the same with or without it." },
    ],
  },
];

export const DEFAULT_APP_TAB = "learn";
