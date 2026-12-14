export type TripPhoto = { src: string; title: string; author: string; source: string; license: 'CC0 1.0' | 'CC BY-SA 4.0' | 'CC BY 2.0' }

const commons = (filename: string) => 'https://commons.wikimedia.org/wiki/File:' + encodeURIComponent(filename.replace(/ /g, '_'))

export const tripPhotos = {
  cover: { src: '/art/xian-yongning.webp', title: '西安城墙 · 永宁门', author: 'KQuhen', source: commons('Xian Yongning Gate.jpg'), license: 'CC BY-SA 4.0' },
  wall: { src: '/art/xian-city-wall.webp', title: '西安城墙', author: 'H2v5o68z', source: commons("City wall of Xi'an.jpg"), license: 'CC0 1.0' },
  beilin: { src: '/art/xian-beilin.webp', title: '西安碑林博物馆入口', author: 'Gary Todd', source: commons('Beilin Stone Museum Entrance (9914463304).jpg'), license: 'CC0 1.0' },
  museum: { src: '/art/xian-museum.webp', title: '陕西历史博物馆', author: 'Wang Zhongyin', source: commons('Shaanxi History Museum.jpg'), license: 'CC BY-SA 4.0' },
  plaza: { src: '/art/xian-pagoda-plaza.webp', title: '西安大雁塔北广场', author: 'xiquinhosilva', source: commons('Dayanta North Square 51372-Xian (27936045532).jpg'), license: 'CC BY 2.0' },
  pagoda: { src: '/art/xian-pagoda.webp', title: '西安大雁塔外观', author: '沈澄心', source: commons('Giant Wild Goose Pagoda 20240806 16.jpg'), license: 'CC0 1.0' },
} as const satisfies Record<string, TripPhoto>

const qingdao = {
  pier: { src: '/art/qingdao-pier.jpg', title: '青岛栈桥', author: 'Windmemories', source: commons('20240729 Zhanqiao 02.jpg'), license: 'CC BY-SA 4.0' },
  cathedral: { src: '/art/qingdao-cathedral.jpg', title: '圣弥厄尔主教座堂', author: 'K.Y.K.Z.K.', source: commons("St. Michael's Cathedral in Qingdao.jpg"), license: 'CC BY-SA 4.0' },
  signal: { src: '/art/qingdao-signal.jpg', title: '青岛信号山', author: 'Windmemories', source: commons('20240729 Qingdao Signal Hill.jpg'), license: 'CC BY-SA 4.0' },
  badaguan: { src: '/art/qingdao-badaguan.jpg', title: '八大关 · 花石楼', author: 'TSVC1190', source: commons('花石楼.jpg'), license: 'CC BY-SA 4.0' },
  square: { src: '/art/qingdao-square.jpg', title: '青岛五四广场', author: 'xiquinhosilva', source: commons('51361-Qingdao May Fourth Square.jpg'), license: 'CC BY 2.0' },
  sailing: { src: '/art/qingdao-sailing.jpg', title: '青岛奥林匹克帆船中心', author: 'Gmbsfd', source: commons('Qingdao International Sailing Centre 20180515-1.jpg'), license: 'CC BY-SA 4.0' },
} as const satisfies Record<string, TripPhoto>

const qingdaoByName = new Map<string, TripPhoto>([
  ['栈桥', qingdao.pier], ['青岛栈桥', qingdao.pier],
  ['圣弥厄尔教堂', qingdao.cathedral], ['圣弥额尔教堂', qingdao.cathedral], ['圣弥额尔主教座堂', qingdao.cathedral],
  ['圣弥厄尔主教座堂', qingdao.cathedral], ['青岛圣弥额尔主教座堂', qingdao.cathedral], ['青岛天主教堂', qingdao.cathedral],
  ['信号山公园', qingdao.signal], ['青岛信号山公园', qingdao.signal], ['信号山', qingdao.signal],
  ['八大关', qingdao.badaguan], ['八大关风景区', qingdao.badaguan], ['花石楼', qingdao.badaguan],
  ['五四广场', qingdao.square], ['青岛五四广场', qingdao.square],
  ['青岛奥林匹克帆船中心', qingdao.sailing], ['奥林匹克帆船中心', qingdao.sailing], ['青岛奥帆中心', qingdao.sailing], ['奥帆中心', qingdao.sailing],
])

const tidy = (value: string) => value.trim().replace(/[（(]示例[）)]$/, '').trim()
export const isXian = (city: string) => ['西安', '西安市'].includes(tidy(city))
export const findTripPhoto = (city: string, name: string): TripPhoto | undefined => {
  if (['青岛', '青岛市'].includes(tidy(city))) return qingdaoByName.get(tidy(name))
  if (!isXian(city)) return undefined
  switch (tidy(name)) {
    case '西安城墙': case '西安明城墙': return tripPhotos.wall
    case '永宁门': case '西安城墙永宁门': return tripPhotos.cover
    case '碑林博物馆': case '西安碑林博物馆': return tripPhotos.beilin
    case '陕西历史博物馆': return tripPhotos.museum
    case '大雁塔北广场': case '西安大雁塔北广场': return tripPhotos.plaza
    case '大雁塔': case '西安大雁塔': return tripPhotos.pagoda
    default: return undefined
  }
}
