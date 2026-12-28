/** /privacy — privacy policy of the static site. */
import { Shield } from 'lucide-react';

export default function Privacy() {
  return (
    <div className="max-w-2xl mx-auto px-4 sm:px-6 py-10">
      <h1 className="text-2xl font-bold mb-6 inline-flex items-center gap-2.5">
        <Shield className="h-6 w-6 text-accent-ink" aria-hidden /> Privacidad
      </h1>
      <div className="panel p-6 space-y-5 text-sm leading-relaxed text-muted">
        <section>
          <h2 className="font-semibold text-ink mb-1.5">Sin cuentas, sin tracking</h2>
          <p>
            El sitio no requiere inicio de sesión, no usa cookies
            de terceros, no incluye analytics ni envía datos de navegación a ningún servidor.
          </p>
        </section>
        <section>
          <h2 className="font-semibold text-ink mb-1.5">Tu exploración queda en tu navegador</h2>
          <p>
            El historial de exploración (conceptos y vistas recientes) se guarda en IndexedDB
            de tu navegador, sin cuenta y sin salir de tu dispositivo. Podés borrarlo desde
            la paleta de búsqueda o limpiando los datos del sitio. El tema elegido se guarda
            en localStorage, igual que tu progreso de aprendizaje y tus planes.
          </p>
        </section>
        <section>
          <h2 className="font-semibold text-ink mb-1.5">Planificador y chat (opcionales)</h2>
          <p>
            Para responder, el proyecto que se describe y las preguntas del chat se envían a dos
            servicios de IA: Groq, que ejecuta el modelo que redacta, y Google (Gemini), que
            interpreta el texto para buscar en el mapa. Google puede usar los textos del nivel
            gratuito para mejorar sus productos. Conviene no escribir datos personales ni
            información confidencial.
          </p>
          <p className="mt-2">
            Los conceptos marcados como sabidos y los planes guardados no se envían. Para limitar el
            uso, el servidor cuenta las consultas por dirección IP. Este sitio no guarda los textos.
          </p>
        </section>
        <section>
          <h2 className="font-semibold text-ink mb-1.5">Contenido</h2>
          <p>
            Los conceptos provienen del vault personal del autor, procesados por un
            pipeline determinista con compuerta de publicación: sin canarios, sin secretos,
            con hashes verificables. Las afirmaciones sin fuente llevan marca visible
            «sin verificar».
          </p>
        </section>
      </div>
    </div>
  );
}