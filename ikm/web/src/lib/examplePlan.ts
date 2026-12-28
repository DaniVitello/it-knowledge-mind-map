/** Example projects of the landing. They come from plans of the real planner, shortened.
 * A test checks their concepts and their order against the published map, so that an
 * example never promises something false. */
export interface ExamplePlan {
  name: string;
  goal: string;
  tasks: { title: string; doneWhen: string; concepts: { uid: string; title: string; slug: string; area: string }[] }[];
}

export const EXAMPLES: ExamplePlan[] = [
  {
    name: 'Panel de resultados',
    goal: 'Un panel que muestre a la dirección las ventas y los costos de cada mes',
    tasks: [
      {
        title: 'Guardar las ventas y los costos',
        doneWhen: 'Las tablas aceptan un mes real completo.',
        concepts: [
          { uid: 'c_W4GRE7UMJ6', title: 'SQL', slug: 'sql', area: 'database' },
          { uid: 'c_3GNOH5HEH5', title: 'Data Modeling', slug: 'data-modeling', area: 'database' },
        ],
      },
      {
        title: 'Revisar la calidad de los datos',
        doneWhen: 'Los totales coinciden con los de contabilidad.',
        concepts: [
          { uid: 'c_36OGTOCIKG', title: 'Data Quality', slug: 'data-quality', area: 'database' },
          { uid: 'c_OAPY46OJKC', title: 'Data Cleaning', slug: 'data-cleaning', area: 'database' },
        ],
      },
      {
        title: 'Publicar el resumen de cada mes',
        doneWhen: 'Una consulta devuelve las ventas y los costos agrupados por mes.',
        concepts: [
          { uid: 'c_MBMF42FTPA', title: 'APIs', slug: 'apis', area: 'backend' },
          { uid: 'c_LG2UZSQPXG', title: 'API Design', slug: 'api-design', area: 'software-engineering' },
        ],
      },
      {
        title: 'Mostrar los resultados',
        doneWhen: 'La dirección compara dos meses sin pedir ayuda.',
        concepts: [
          { uid: 'c_KFFEDHVX2D', title: 'Data fetching', slug: 'data-fetching', area: 'frontend' },
          { uid: 'c_VIGZHRVRFY', title: 'Data Visualization', slug: 'data-visualization', area: 'database' },
        ],
      },
    ],
  },
  {
    name: 'CRM de ventas',
    goal: 'Un CRM que indique al equipo de ventas a qué clientes llamar primero',
    tasks: [
      {
        title: 'Modelar clientes y contactos',
        doneWhen: 'Cada cliente guarda su historial y su última compra.',
        concepts: [
          { uid: 'c_3GNOH5HEH5', title: 'Data Modeling', slug: 'data-modeling', area: 'database' },
          { uid: 'c_HIO7YVG2DS', title: 'JOINs', slug: 'joins', area: 'database' },
        ],
      },
      {
        title: 'Definir la prioridad de cada cliente',
        doneWhen: 'El equipo de ventas aprueba el orden de una lista real.',
        concepts: [
          { uid: 'c_TW757IOGRQ', title: 'Prioritization', slug: 'prioritization', area: 'product-management' },
          { uid: 'c_P2ZB42B6RQ', title: 'Funnels', slug: 'funnels', area: 'product-management' },
        ],
      },
      {
        title: 'Entregar la lista ordenada',
        doneWhen: 'Una consulta devuelve los clientes de mayor a menor prioridad.',
        concepts: [
          { uid: 'c_MBMF42FTPA', title: 'APIs', slug: 'apis', area: 'backend' },
          { uid: 'c_BHKPT7WX3D', title: 'ORM / Data Access', slug: 'orm-data-access', area: 'backend' },
        ],
      },
      {
        title: 'Mostrar la lista al equipo',
        doneWhen: 'Una persona filtra su zona y sabe a quién llamar.',
        concepts: [
          { uid: 'c_YPMUNOMCWL', title: 'Formularios', slug: 'formularios', area: 'frontend' },
          { uid: 'c_FEMWCHWWED', title: 'States & Feedback', slug: 'states-feedback', area: 'ux-ui' },
        ],
      },
    ],
  },
  {
    name: 'Publicación automática',
    goal: 'Un flujo que pruebe y publique automáticamente el código de mi equipo',
    tasks: [
      {
        title: 'Ordenar el repositorio',
        doneWhen: 'Todo cambio entra por una rama y queda registrado.',
        concepts: [
          { uid: 'c_X4YMC3NLRL', title: 'Git / Version Control', slug: 'git-version-control', area: 'software-engineering' },
        ],
      },
      {
        title: 'Escribir las pruebas',
        doneWhen: 'Un error puesto a propósito hace fallar las pruebas.',
        concepts: [
          { uid: 'c_QSNPL7HRIY', title: 'Testing', slug: 'testing', area: 'software-engineering' },
          { uid: 'c_GQ3G6NABQ6', title: 'Testing Backend', slug: 'testing-backend', area: 'backend' },
        ],
      },
      {
        title: 'Ejecutarlas en cada cambio',
        doneWhen: 'Un cambio con errores no se puede publicar.',
        concepts: [
          { uid: 'c_NWJKJRLXFG', title: 'CI/CD', slug: 'ci-cd', area: 'software-engineering' },
          { uid: 'c_K5E3UA3HBU', title: 'Containers', slug: 'containers', area: 'os-linux' },
        ],
      },
      {
        title: 'Publicar y vigilar',
        doneWhen: 'Una versión nueva llega a producción y se ve si algo falla.',
        concepts: [
          { uid: 'c_YVRZUYOANU', title: 'Deploy & Infraestructura', slug: 'deploy-infraestructura', area: 'backend' },
          { uid: 'c_H7VQOVE2NF', title: 'Observabilidad', slug: 'observabilidad', area: 'backend' },
        ],
      },
    ],
  },
];
