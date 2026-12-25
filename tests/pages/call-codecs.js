// The video formats that a call offers, and calls that agree on some of them only.
const listed = (side) => side.getCapabilities('video').codecs;
const written = (codec) => [codec.mimeType, codec.sdpFmtpLine].filter(Boolean).join(' ');

async function offered() {
  const connection = new RTCPeerConnection();
  connection.addTransceiver('video');
  const {sdp} = await connection.createOffer();
  connection.close();
  return [...sdp.matchAll(/a=fmtp:\d+ (.*(?:profile-level-id|tx-mode).*)/g)].map((line) => line[1]);
}

// Sends a canvas from one connection to another with these formats, in this order.
async function call(...wanted) {
  const codecs = wanted.map((test) => listed(RTCRtpReceiver).find((codec) => test.test(written(codec))));
  if (codecs.includes(undefined)) return 'not listed';
  const canvas = document.createElement('canvas');
  canvas.width = 640; canvas.height = 360;
  const context = canvas.getContext('2d');
  let step = 0;
  const drawing = setInterval(() => { context.fillStyle = `hsl(${step += 9} 80% 50%)`; context.fillRect(step % 600, 40, 60, 60); }, 30);
  const [from, to] = [new RTCPeerConnection(), new RTCPeerConnection()];
  from.onicecandidate = ({candidate}) => to.addIceCandidate(candidate);
  to.onicecandidate = ({candidate}) => from.addIceCandidate(candidate);
  try {
    const track = canvas.captureStream(30).getVideoTracks()[0];
    from.addTransceiver(track, {direction: 'sendonly'}).setCodecPreferences(codecs);
    await from.setLocalDescription();
    await to.setRemoteDescription(from.localDescription);
    await to.setLocalDescription();
    await from.setRemoteDescription(to.localDescription);
    for (const end = performance.now() + 15000; performance.now() < end; await new Promise((resolve) => setTimeout(resolve, 100))) {
      const stats = [...(await to.getStats()).values()];
      const received = stats.find((one) => one.type === 'inbound-rtp' && one.framesDecoded > 5);
      if (received) return written(stats.find((one) => one.id === received.codecId));
    }
    return 'no picture';
  } finally {
    clearInterval(drawing); from.close(); to.close();
  }
}

const describe = async (method, contentType) => {
  const answer = await navigator.mediaCapabilities[method]({type: 'webrtc', video: {contentType, width: 1280, height: 720, bitrate: 2e6, framerate: 30}});
  return [answer.supported, answer.powerEfficient];
};

addEventListener('load', async () => {
  const result = {};
  try {
    result.sends = listed(RTCRtpSender).map(written);
    result.receives = listed(RTCRtpReceiver).map(written);
    result.offered = await offered();
    const high = 'video/H264;level-asymmetry-allowed=1;packetization-mode=1;profile-level-id=64001f';
    for (const type of ['video/VP8', 'video/VP9', 'video/H264', high, 'video/H265', 'video/AV1']) {
      result[type] = {decodes: await describe('decodingInfo', type), encodes: await describe('encodingInfo', type)};
    }
    result.vp8 = await call(/VP8/);
    result.high = await call(/packetization-mode=1;profile-level-id=64/);
    result.hevc = await call(/H265/, /VP8/);
  } catch (error) {
    result.error = String(error.stack || error);
  }
  await fetch(`/result${location.search}`, {method: 'POST', body: JSON.stringify(result)});
});
