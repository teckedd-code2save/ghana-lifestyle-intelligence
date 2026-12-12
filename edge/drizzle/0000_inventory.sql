CREATE TABLE `decisions` (
	`id` text PRIMARY KEY NOT NULL,
	`status` text NOT NULL,
	`updated` text NOT NULL
);
--> statement-breakpoint
CREATE TABLE `submissions` (
	`id` text PRIMARY KEY NOT NULL,
	`place_key` text NOT NULL,
	`body` text NOT NULL
);
--> statement-breakpoint
CREATE UNIQUE INDEX `submissions_place_key_unique` ON `submissions` (`place_key`);