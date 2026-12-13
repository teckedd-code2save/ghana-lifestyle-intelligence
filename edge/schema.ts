import { sqliteTable, text } from "drizzle-orm/sqlite-core";
export const places = sqliteTable("submissions", {
  id: text("id").primaryKey(),
  key: text("place_key").unique().notNull(),
  body: text("body").notNull(),
});
export const decisions = sqliteTable("decisions", {
  id: text("id").primaryKey(),
  status: text("status").notNull(),
  updated: text("updated").notNull(),
});
