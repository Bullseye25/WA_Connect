import 'dotenv/config';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

export const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');

export const cfg = {
  modalUrl: (process.env.MODAL_ENDPOINT_URL ?? '').replace(/\/+$/, ''),
  modalToken: process.env.MODAL_AUTH_TOKEN ?? '',
  fallbackAllowed: (process.env.ALLOWED_NUMBER ?? '').replace(/\D/g, ''),
  allowedFile: path.join(ROOT, 'allowed_numbers.txt'),
  knowledgeDir: path.join(ROOT, 'knowledge'),
  ticketsDir: path.join(ROOT, 'Tickets'),
  bookingDir: path.join(ROOT, 'Booking'),
  authDir: path.join(ROOT, 'auth'),
};
