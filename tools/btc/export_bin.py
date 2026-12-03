"""Writes the app's assets/btc.bin (magic BTC1, mean, std as f32, then every tensor as f16 in a fixed order)
from a BTC state dict (original .pt via loadpt, or a fine-tuned one saved as .npz of numpy arrays).
Usage: export_bin.py weights.(pt|npz) out.bin"""
import sys, struct, numpy as np

def tensors(sd):
    p = 'self_attn_layers.'
    yield sd[p + 'embedding_proj.weight']
    for i in range(8):
        for blk in ('attn_block', 'backward_attn_block'):
            b = f'{p}self_attn_layers.{i}.{blk}.'
            a = b + 'multi_head_attention.'
            for n in ('query_linear', 'key_linear', 'value_linear', 'output_linear'):
                yield sd[a + n + '.weight']
            c = b + 'positionwise_convolution.layers.'
            # conv weights as [out][tap][in] (the app's layout)
            yield np.asarray(sd[c + '0.conv.weight']).transpose(0, 2, 1); yield sd[c + '0.conv.bias']
            yield np.asarray(sd[c + '1.conv.weight']).transpose(0, 2, 1); yield sd[c + '1.conv.bias']
            for n in ('layer_norm_mha.gamma', 'layer_norm_mha.beta', 'layer_norm_ffn.gamma', 'layer_norm_ffn.beta'):
                yield sd[b + n]
        yield sd[f'{p}self_attn_layers.{i}.linear.weight']; yield sd[f'{p}self_attn_layers.{i}.linear.bias']
    yield sd[p + 'layer_norm.gamma']; yield sd[p + 'layer_norm.beta']
    yield sd['output_layer.output_projection.weight']; yield sd['output_layer.output_projection.bias']

def load_any(path):
    if path.endswith('.npz'):
        z = np.load(path)
        sd = {k: z[k] for k in z.files if k not in ('mean', 'std')}
        return sd, float(z['mean']), float(z['std'])
    from loadpt import load
    ck = load(path)
    return ck['model'], float(ck['mean']), float(ck['std'])

def write(sd, mean, std, out):
    with open(out, 'wb') as f:
        f.write(b'BTC1' + struct.pack('<ff', mean, std))
        for t in tensors(sd):
            f.write(np.ascontiguousarray(np.asarray(t, np.float32)).astype('<f2').tobytes())

if __name__ == '__main__':
    sd, m, s = load_any(sys.argv[1])
    write(sd, m, s, sys.argv[2])
