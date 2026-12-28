/** Example of the landing. A test checks that its concepts and its order match the
 * published map, so that the example never promises something false. */
export const EXAMPLE_GOAL = 'Una app que ordene las entregas de una empresa de logística con IA';

export const EXAMPLE_TASKS = [
  {
    title: 'Guardar los pedidos y los camiones',
    doneWhen: 'Un día real de entregas queda guardado y se puede consultar.',
    concepts: [
      { uid: 'c_W4GRE7UMJ6', title: 'SQL', slug: 'sql', area: 'database' },
      { uid: 'c_3GNOH5HEH5', title: 'Data Modeling', slug: 'data-modeling', area: 'database' },
    ],
  },
  {
    title: 'Publicar los pedidos en una API',
    doneWhen: 'Un pedido creado desde afuera aparece en la base.',
    concepts: [
      { uid: 'c_MBMF42FTPA', title: 'APIs', slug: 'apis', area: 'backend' },
      { uid: 'c_OD7QLNQ7GN', title: 'JSON & APIs', slug: 'json-apis', area: 'frontend' },
    ],
  },
  {
    title: 'Predecir las entregas de mañana',
    doneWhen: 'Acierta más que repetir el número de la semana pasada.',
    concepts: [
      { uid: 'c_GQXGQSF53L', title: 'Python & Programming', slug: 'python-programming', area: 'ai-engineering' },
      { uid: 'c_LAYNEBDIRF', title: 'Machine Learning Fundamentals', slug: 'machine-learning-fundamentals', area: 'ai-engineering' },
    ],
  },
  {
    title: 'Mostrar las entregas del día',
    doneWhen: 'Se encuentra una entrega atrasada en menos de un minuto.',
    concepts: [
      { uid: 'c_KFFEDHVX2D', title: 'Data fetching', slug: 'data-fetching', area: 'frontend' },
      { uid: 'c_VIGZHRVRFY', title: 'Data Visualization', slug: 'data-visualization', area: 'database' },
    ],
  },
];

export const EXAMPLE_GAP = 'Optimización de rutas de vehículos';
