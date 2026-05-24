import asyncio
import logging
import struct
import math
from localtorrent.engine.peer import PeerConnection
from localtorrent.engine.piece_picker import PiecePicker

logger = logging.getLogger(__name__)

class PeerManager:
    def __init__(self, torrent):
        self.torrent = torrent
        self.peers = set()
        self.max_peers = 30
        self.piece_picker = PiecePicker(torrent)
        
        # Buffer downloaded blocks of incomplete pieces
        # piece_buffers: { piece_index: bytearray(piece_length) }
        self.piece_buffers = {}
        # received_blocks_per_piece: { piece_index: set(block_offsets) }
        self.received_blocks_per_piece = {}
        
        self._choke_task = asyncio.create_task(self._choke_loop())

    async def add_peer(self, peer: PeerConnection):
        if len(self.peers) >= self.max_peers:
            logger.info("Max peers reached, rejecting peer")
            await peer.close()
            return

        # Initialize peer bitfield
        peer.peer_bitfield = [False] * self.torrent.total_pieces

        self.peers.add(peer)
        logger.info(f"Added peer {peer.ip}:{peer.port}. Total peers: {len(self.peers)}")

        # Send Bitfield if we have any pieces
        if any(self.torrent.bitfield):
            bitfield_len = math.ceil(self.torrent.total_pieces / 8)
            bitfield_payload = bytearray(bitfield_len)
            for i, has_piece in enumerate(self.torrent.bitfield):
                if has_piece:
                    byte_idx = i // 8
                    bit_idx = 7 - (i % 8)
                    bitfield_payload[byte_idx] |= (1 << bit_idx)
            try:
                await peer.send_message(0x01, bytes(bitfield_payload))
            except Exception as e:
                logger.error(f"Failed to send bitfield to {peer.ip}: {e}")
                await self.remove_peer(peer)
                return

        # Unchoke peer immediately if we have space (less than 4 active unchoked peers)
        active_unchoked = [p for p in self.peers if not p.am_choking]
        if len(active_unchoked) < 4:
            await self.unchoke_peer(peer)

        asyncio.create_task(self._peer_message_loop(peer))

    async def remove_peer(self, peer: PeerConnection):
        if peer in self.peers:
            self.peers.remove(peer)
            # Return pending requests to piece picker so other peers can request them
            for piece_index, offset, length in peer.pending_requests:
                self.piece_picker.cancel_requested_block(piece_index, offset)
            peer.pending_requests.clear()
            # Remove peer's bitfield from piece picker rarity counts
            if hasattr(peer, 'peer_bitfield_bytes'):
                self.piece_picker.remove_peer_bitfield(peer.peer_bitfield_bytes)
            if peer.is_connected:
                await peer.close()
            logger.info(f"Removed peer {peer.ip}:{peer.port}. Total peers: {len(self.peers)}")

    async def broadcast(self, msg_id: int, payload: bytes):
        for peer in self.peers:
            if peer.is_connected:
                try:
                    await peer.send_message(msg_id, payload)
                except Exception as e:
                    logger.error(f"Error broadcasting to {peer.ip}: {e}")

    async def choke_peer(self, peer: PeerConnection):
        if not peer.am_choking:
            try:
                await peer.send_message(0x07) # Choke
                peer.am_choking = True
                logger.debug(f"Choked peer {peer.ip}")
            except Exception as e:
                logger.error(f"Failed to send choke to {peer.ip}: {e}")

    async def unchoke_peer(self, peer: PeerConnection):
        if peer.am_choking:
            try:
                await peer.send_message(0x08) # Unchoke
                peer.am_choking = False
                logger.debug(f"Unchoked peer {peer.ip}")
            except Exception as e:
                logger.error(f"Failed to send unchoke to {peer.ip}: {e}")

    async def _choke_loop(self):
        while True:
            await asyncio.sleep(10)
            if not self.peers:
                continue

            connected_peers = [p for p in self.peers if p.is_connected]
            
            # Simple strategy: unchoke first 4, choke the rest
            to_unchoke = connected_peers[:4]
            to_choke = connected_peers[4:]

            for p in to_unchoke:
                await self.unchoke_peer(p)
            for p in to_choke:
                await self.choke_peer(p)

    async def _send_requests(self, peer: PeerConnection):
        if peer.peer_choking or not peer.is_connected:
            return
        while len(peer.pending_requests) < peer.max_pending_requests:
            req = self.piece_picker.get_next_block_request(peer.peer_bitfield)
            if req is None:
                break
            piece_index, offset, length = req
            peer.pending_requests.append(req)
            payload = struct.pack(">III", piece_index, offset, length)
            try:
                await peer.send_message(0x03, payload)
            except Exception as e:
                logger.error(f"Failed to send request to {peer.ip}: {e}")
                break

    async def _peer_message_loop(self, peer: PeerConnection):
        try:
            while peer.is_connected:
                msg_id, payload = await peer.read_message()
                
                if msg_id == -1: # Disconnected
                    break
                    
                if msg_id == 0x07: # Choke
                    peer.peer_choking = True
                    # If choked, clear pending requests to re-request elsewhere
                    for piece_index, offset, length in peer.pending_requests:
                        self.piece_picker.cancel_requested_block(piece_index, offset)
                    peer.pending_requests.clear()
                elif msg_id == 0x08: # Unchoke
                    peer.peer_choking = False
                    await self._send_requests(peer)
                elif msg_id == 0x01: # Bitfield
                    peer.peer_bitfield_bytes = payload
                    peer.peer_bitfield = [False] * self.torrent.total_pieces
                    for i in range(self.torrent.total_pieces):
                        byte_idx = i // 8
                        bit_idx = 7 - (i % 8)
                        if byte_idx < len(payload):
                            if payload[byte_idx] & (1 << bit_idx):
                                peer.peer_bitfield[i] = True
                    self.piece_picker.add_peer_bitfield(payload)
                    await self._send_requests(peer)
                elif msg_id == 0x02: # Have
                    if len(payload) == 4:
                        piece_index = struct.unpack(">I", payload)[0]
                        if 0 <= piece_index < self.torrent.total_pieces:
                            peer.peer_bitfield[piece_index] = True
                            self.piece_picker.add_peer_have(piece_index)
                            await self._send_requests(peer)
                elif msg_id == 0x03: # Request
                    if len(payload) == 12:
                        piece_index, offset, length = struct.unpack(">III", payload)
                        if not peer.am_choking:
                            if 0 <= piece_index < self.torrent.total_pieces and self.torrent.bitfield[piece_index]:
                                try:
                                    piece_data = await self.torrent.read_piece(piece_index)
                                    if piece_data:
                                        block_data = piece_data[offset:offset+length]
                                        header = struct.pack(">II", piece_index, offset)
                                        await peer.send_message(0x04, header + block_data)
                                except Exception as e:
                                    logger.error(f"Error reading piece {piece_index} for request: {e}")
                elif msg_id == 0x04: # Piece
                    if len(payload) >= 8:
                        piece_index, offset = struct.unpack(">II", payload[:8])
                        block_data = payload[8:]
                        length = len(block_data)
                        
                        req = (piece_index, offset, length)
                        if req in peer.pending_requests:
                            peer.pending_requests.remove(req)
                        
                        if not self.torrent.bitfield[piece_index]:
                            if piece_index not in self.piece_buffers:
                                expected_piece_length = min(
                                    self.torrent.piece_length,
                                    self.torrent.total_size - piece_index * self.torrent.piece_length
                                )
                                self.piece_buffers[piece_index] = bytearray(expected_piece_length)
                                self.received_blocks_per_piece[piece_index] = set()
                            
                            buf = self.piece_buffers[piece_index]
                            buf[offset:offset+length] = block_data
                            self.received_blocks_per_piece[piece_index].add(offset)
                            
                            self.piece_picker.block_received(piece_index, offset)
                            
                            expected_piece_length = len(buf)
                            expected_blocks_count = math.ceil(expected_piece_length / 16384)
                            
                            if len(self.received_blocks_per_piece[piece_index]) == expected_blocks_count:
                                piece_data = bytes(buf)
                                success = await self.torrent.write_piece(piece_index, piece_data)
                                
                                # Clean up buffers
                                if piece_index in self.piece_buffers:
                                    del self.piece_buffers[piece_index]
                                if piece_index in self.received_blocks_per_piece:
                                    del self.received_blocks_per_piece[piece_index]
                                if piece_index in self.piece_picker.requested_blocks:
                                    del self.piece_picker.requested_blocks[piece_index]
                                
                                if success:
                                    logger.info(f"Successfully downloaded and verified piece {piece_index} for '{self.torrent.name}'")
                                    have_payload = struct.pack(">I", piece_index)
                                    await self.broadcast(0x02, have_payload)
                                else:
                                    logger.warning(f"Hash mismatch for piece {piece_index} of '{self.torrent.name}'! Redownloading...")
                                    
                        await self._send_requests(peer)
                
        except Exception as e:
            logger.error(f"Error in message loop for {peer.ip}: {e}")
        finally:
            await self.remove_peer(peer)
