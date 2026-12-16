import { post, put, del } from './client.js';

export const INDEX_TYPES = ['', 'primary', 'unique', 'index', 'fulltext', 'spatial'];

export function listTables(dbName) {
  return post('/table/list', { db_name: dbName });
}

export function getTableStructure(dbName, tableName) {
  return post('/table/structure', { db_name: dbName, table_name: tableName });
}

export function getTableContent(dbName, tableName, limit = 10) {
  return post('/table/content', { db_name: dbName, table_name: tableName, limit });
}

export function createTable(dbName, tableName, columnsDef) {
  return post('/table/create', { db_name: dbName, table_name: tableName, columns_def: columnsDef });
}

export function addColumn(dbName, tableName, columnName, columnType) {
  return post('/table/column/add', {
    db_name: dbName,
    table_name: tableName,
    column_name: columnName,
    column_type: columnType,
  });
}

export function insertRow(dbName, tableName, data) {
  return post('/table/insert', { db_name: dbName, table_name: tableName, data });
}

export function updateRow(dbName, tableName, updateValues, where) {
  return put('/table/update', {
    db_name: dbName,
    table_name: tableName,
    update_values: updateValues,
    where,
  });
}

export function deleteRow(dbName, tableName, where) {
  return del('/table/row', {
    db_name: dbName,
    table_name: tableName,
    where,
  });
}

export function clearTable(dbName, tableName) {
  return del('/table/clear', { db_name: dbName, table_name: tableName });
}

export function dropTable(dbName, tableName) {
  return del('/table/drop', { db_name: dbName, table_name: tableName });
}