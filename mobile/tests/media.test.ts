import * as ImageManipulator from 'expo-image-manipulator';
import { compressForUpload, JPEG_QUALITY, MAX_EDGE } from '@/lib/media';

jest.mock('expo-image-manipulator', () => ({
  SaveFormat: { JPEG: 'jpeg' },
  ImageManipulator: { manipulate: jest.fn() },
}));

const manipulate = ImageManipulator.ImageManipulator.manipulate as unknown as jest.Mock;

/** A chainable fake: manipulate(src).resize(..).renderAsync() -> image with saveAsync. */
function fakeImage(width: number, height: number) {
  const resized: unknown[] = [];
  const saveAsync = jest.fn(async () => ({ uri: 'file:///small.jpg' }));
  const sized = { width: width > height ? MAX_EDGE : Math.round((width / height) * MAX_EDGE), height: height > width ? MAX_EDGE : Math.round((height / width) * MAX_EDGE), saveAsync };
  const loaded = { width, height, saveAsync };
  manipulate.mockImplementation((src: unknown) => ({
    resize: (r: unknown) => { resized.push(r); return { renderAsync: async () => sized }; },
    renderAsync: async () => (typeof src === 'string' ? loaded : sized),
  }));
  return { resized, saveAsync };
}

describe('compressForUpload', () => {
  beforeEach(() => manipulate.mockReset());

  it('shrinks a large landscape photo to 1600 px wide and re-encodes it as JPEG', async () => {
    const { resized, saveAsync } = fakeImage(4000, 3000);
    await expect(compressForUpload('file:///big.jpg', 'image/jpeg')).resolves.toEqual({ uri: 'file:///small.jpg', mime: 'image/jpeg' });
    expect(resized).toEqual([{ width: MAX_EDGE }]);
    expect(saveAsync).toHaveBeenCalledWith({ compress: JPEG_QUALITY, format: 'jpeg' });
  });

  it('limits the height of a portrait photo', async () => {
    const { resized } = fakeImage(3000, 4000);
    await compressForUpload('file:///big.jpg', 'image/jpeg');
    expect(resized).toEqual([{ height: MAX_EDGE }]);
  });

  it('does not enlarge a small photo', async () => {
    const { resized } = fakeImage(800, 600);
    await compressForUpload('file:///small.jpg', 'image/png');
    expect(resized).toEqual([]);
  });

  it('leaves unsupported types alone', async () => {
    await expect(compressForUpload('file:///a.gif', 'image/gif')).resolves.toEqual({ uri: 'file:///a.gif', mime: 'image/gif' });
    expect(manipulate).not.toHaveBeenCalled();
  });

  it('sends the original when the device cannot re-encode it', async () => {
    manipulate.mockImplementation(() => { throw new Error('boom'); });
    await expect(compressForUpload('file:///big.jpg', 'image/jpeg')).resolves.toEqual({ uri: 'file:///big.jpg', mime: 'image/jpeg' });
  });
});
