import {z} from 'zod';
import {preferenceSchema,styles,genres} from './validation';
import {channelMapSchema} from './studio-controls';
export const profileSchema=z.object({kind:z.literal('profile'),id:z.string().uuid(),name:z.string().trim().min(1).max(100),preferences:preferenceSchema,style:z.enum(styles).exclude(['reference']),genre:z.enum(genres).nullable().default(null),channels:channelMapSchema.default({}),targetLufs:z.number().min(-24).max(-8).nullable().default(null)});
export const albumSchema=z.object({kind:z.literal('album'),id:z.string().uuid(),name:z.string().trim().min(1).max(100),projectIds:z.array(z.string().uuid()).max(30),anchorJobId:z.string().uuid().nullable().default(null),profileId:z.string().uuid().nullable().default(null)});
export const librarySchema=z.discriminatedUnion('kind',[profileSchema,albumSchema]);
export type Profile=z.infer<typeof profileSchema>;export type Album=z.infer<typeof albumSchema>;export type LibraryItem=z.infer<typeof librarySchema>;
