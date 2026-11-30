export const articles = Object.values(
  import.meta.glob('../../../data/news/*.json', { eager: true, import: 'default' })
).filter((item: any) => ['approved', 'published'].includes(item.status)) as any[];
