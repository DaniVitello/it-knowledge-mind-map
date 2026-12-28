/** Route of a question and the fixed replies. Decided by code, not by the model. */
import { norm } from './text.js';

export type ChatRoute = 'plan' | 'connections' | 'concept' | 'search' | 'out_of_scope';

// These name a discipline of the map, not a project that someone wants to build.
const DISCIPLINE = /project manage(ment|r)|gestion de(l)? proyectos?|product manage(ment|r)/g;
const PROJECT = /\b(proyecto|project|app|aplicacion|application|plataforma|platform|startup|tienda online|sitio web|website|pagina web|bot|sistema|system)\b/;
const BUILD = /\b(construir|crear|hacer|armar|desarrollar|programar|build|make|create|develop)\b/;
const LEARN = /\b(aprender|aprendo|estudiar|estudio|saber|learn|study|know|path|ruta|roadmap|empezar|empiezo|start)\b/;
const WANT = /\b(quiero|quisiera|necesito|me gustaria|i want|i need|i would like)\b/;

/** Someone who wants to build something and asks what it takes: that is a plan. */
export function isProjectGoal(message: string): boolean {
  const p = norm(message).replace(DISCIPLINE, ' ');
  return PROJECT.test(p) && BUILD.test(p) && (LEARN.test(p) || WANT.test(p));
}

export function routeOf(named: number): ChatRoute {
  if (named >= 2) return 'connections';
  return named === 1 ? 'concept' : 'search';
}

const isEnglish = (message: string) =>
  (norm(message).match(/\b(the|what|how|is|are|do|does|i|to|a|and|with|for|my|write|make)\b/g) ?? []).length >= 2;

const REPLIES = {
  plan: {
    es: 'Eso es un proyecto, y para eso está el planificador: lo separa en tareas en orden y vincula cada una con los conceptos que necesita.',
    en: 'That is a project, and the planner is made for it: it splits it into ordered tasks and links each one to the concepts it needs.',
  },
  out_of_scope: {
    es: 'Este chat responde solo sobre los conceptos de IT de este mapa. Se puede preguntar por un concepto, por cómo se conectan varios o por qué aprender para un proyecto.',
    en: 'This chat only answers about the IT concepts of this map. You can ask about a concept, how several connect, or what to learn for a project.',
  },
};

export function fixedReply(route: keyof typeof REPLIES, message: string) {
  return [{ text: REPLIES[route][isEnglish(message) ? 'en' : 'es'], basis: 'general' as const, sources: [] }];
}
