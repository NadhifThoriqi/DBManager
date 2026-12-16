import { get, post, del } from './client.js';

const ENGINES = ['sqlite', 'mysql', 'postgresql'];

function assertEngine(engine) {
  if (!ENGINES.includes(engine)) throw new Error(`Engine database tidak dikenal: ${engine}`);
}

export function createDatabase(engine, dbName) {
  assertEngine(engine);
  return post(`/database/create/${engine}`, { db_name: dbName });
}

export function showDatabases(engine) {
  assertEngine(engine);
  return get(`/database/show/${engine}`);
}

export function deleteDatabase(engine, dbName) {
  assertEngine(engine);
  return del(`/database/delete/${engine}`, { db_name: dbName });
}

export const DB_ENGINES = ENGINES;