// Reads every place a page finds a WebRTC address: icecandidate, icecandidateerror, the
// SDP with its c= line, getStats(), RTCIceTransport and a remote description, then
// connects two peer connections of the page. Posts it all to /result.
// tests/test_webrtc_address.py loads it with ?token=, &stun=, &own=, &turn=, &stunName= and &turnName=
// (server URLs), &unknown=, an mDNS name that nobody has, and &remoteName=, a host name that
// does not resolve.

const query = new URLSearchParams(location.search);
const token = query.get("token");
const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
const connectionLines = (sdp) => sdp.match(/^c=.*$/gm) || [];

async function gather(iceServers = [], wait = 8000) {
  const pc = new RTCPeerConnection({ iceServers });
  const seen = [];
  const errors = [];
  pc.createDataChannel("x");
  pc.onicecandidateerror = (event) => errors.push({ code: event.errorCode, address: event.address });
  const done = new Promise((resolve) => {
    pc.onicecandidate = ({ candidate }) => {
      if (!candidate) return resolve();
      seen.push({ candidate: candidate.candidate, address: candidate.address, related: candidate.relatedAddress,
        url: candidate.url, lines: connectionLines(pc.localDescription.sdp) });
    };
  });
  await pc.setLocalDescription(await pc.createOffer());
  await Promise.race([done, sleep(wait)]);
  const stats = [...(await pc.getStats()).values()].filter((entry) => entry.type === "local-candidate")
    .map((entry) => ({ type: entry.candidateType, protocol: entry.protocol, address: entry.address,
      related: entry.relatedAddress ?? null }));
  const result = { seen, errors, stats, lines: connectionLines(pc.localDescription.sdp), sdp: pc.localDescription.sdp };
  pc.close();
  return result;
}

async function connect() {
  const a = new RTCPeerConnection();
  const b = new RTCPeerConnection();
  const channel = a.createDataChannel("x");
  const echoed = new Promise((resolve) => {
    channel.onopen = () => channel.send("hello");
    b.ondatachannel = (event) => { event.channel.onmessage = (message) => event.channel.send(message.data + " back"); };
    channel.onmessage = (message) => resolve(message.data);
  });
  a.onicecandidate = ({ candidate }) => { if (candidate) b.addIceCandidate(candidate).catch(() => {}); };
  b.onicecandidate = ({ candidate }) => { if (candidate) a.addIceCandidate(candidate).catch(() => {}); };
  await a.setLocalDescription(await a.createOffer());
  await b.setRemoteDescription(a.localDescription);
  await b.setLocalDescription(await b.createAnswer());
  await a.setRemoteDescription(b.localDescription);
  await a.addIceCandidate({ candidate: "candidate:1 1 udp 2122260223 192.0.2.44 50000 typ host generation 0", sdpMid: "0" });
  await a.addIceCandidate({
    candidate: "candidate:2 1 udp 1686052607 192.0.2.45 50001 typ srflx raddr 10.9.8.7 rport 50002 generation 0", sdpMid: "0" });
  await a.addIceCandidate({
    candidate: `candidate:3 1 udp 2113937151 ${query.get("unknown")} 50003 typ host generation 0`, sdpMid: "0" });
  await a.addIceCandidate({
    candidate: `candidate:4 1 udp 2122260223 ${query.get("remoteName")} 50004 typ host generation 0`, sdpMid: "0" });
  const reply = await Promise.race([echoed, sleep(10000).then(() => null)]);
  const pair = a.sctp.transport.iceTransport.getSelectedCandidatePair();
  const result = {
    reply, state: a.connectionState,
    remote: a.remoteDescription.sdp.match(/^a=candidate:[12] .*$/gm) || [],
    pair: pair && { local: pair.local.candidate, remote: pair.remote.candidate },
  };
  a.close();
  b.close();
  return result;
}

(async () => {
  let values;
  try {
    // A server that stays silent holds gathering for 40 seconds.
    const [own, both] = await Promise.all([[query.get("own")], [query.get("own"), query.get("stun")]]
      .map((urls) => gather([{ urls }], 2500)));
    values = {
      own, both,
      gather: await gather(),
      stun: await gather([{ urls: query.get("stun") }]),
      unresolved: await gather([{ urls: query.get("stunName") }]),
      turn: query.get("turn") ? await gather([{ urls: query.get("turn"), username: "u", credential: "c" }]) : null,
      turnName: await gather([{ urls: query.get("turnName"), username: "u", credential: "c" }]),
      connect: await connect(),
    };
    await sleep(1500);  // An mDNS name is announced a second time after a second.
  } catch (error) {
    values = { error: String(error && error.stack || error) };
  }
  await fetch(`/result?token=${token}`, { method: "POST", body: JSON.stringify(values) });
})();
