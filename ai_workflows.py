"""ComfyUI workflows (API format) for the three image models.

Built from the official ComfyUI workflow templates (Comfy-Org/workflow_templates):
image_qwen_image_edit_2511, image_flux2_klein_*_4b_distilled and image_flux2_fp8.
CI submits every workflow to a real ComfyUI server to check the node names and
inputs.
"""
from __future__ import annotations

from ai_models import FLUX2_DEV, FLUX2_KLEIN, QWEN_EDIT, QWEN_IMAGE, Z_IMAGE

LINE_ART_PROMPT = (
    'Redraw this image as clean black line art on a pure white background, like a '
    'coloring book page: smooth single outlines of every shape and the important inner '
    'details, even line weight, no shading, no hatching, no colour, no fills, no text added. '
    'Keep exactly the same composition, position, size and proportions as the original.')


def _model_loader(variant):
    if variant.loader == 'gguf':
        return {'class_type': 'UnetLoaderGGUF', 'inputs': {'unet_name': variant.diffusion.name}}
    return {'class_type': 'UNETLoader',
            'inputs': {'unet_name': variant.diffusion.name, 'weight_dtype': 'default'}}


def _shared(model, ram_gb, folder):
    return next(f for f in model.shared_files(ram_gb) if f.folder == folder)


MAX_IMAGES = 3      # HENRY II (OpenLab's edit): up to three pictures go into one edit


def input_name(i):
    """The stand-in file name of input picture i (the worker swaps in the real copied name)."""
    return 'input.png' if i == 0 else f'input{i + 1}.png'


def _names(image_name=None, images=None):
    names = [n for n in (images or ([image_name] if image_name else [])) if n]
    return names[:MAX_IMAGES]


def qwen_edit(variant, image_name, prompt, seed, ram_gb=None, prefix='StrokeScribe', images=None):
    """HENRY II (OpenLab): with `images` the edit sees up to three pictures (image1..3); the
    first one sets the size."""
    m = QWEN_EDIT
    names = _names(image_name, images)
    g = {
        '1': _model_loader(variant),
        '2': {'class_type': 'CLIPLoader', 'inputs': {
            'clip_name': _shared(m, ram_gb, 'text_encoders').name, 'type': 'qwen_image',
            'device': 'default'}},
        '3': {'class_type': 'VAELoader', 'inputs': {'vae_name': _shared(m, ram_gb, 'vae').name}},
        '5': {'class_type': 'ModelSamplingAuraFlow', 'inputs': {'model': ['1', 0], 'shift': 3.1}},
        '6': {'class_type': 'CFGNorm', 'inputs': {'model': ['5', 0], 'strength': 1.0}},
        '4': {'class_type': 'LoraLoaderModelOnly', 'inputs': {
            'model': ['6', 0], 'lora_name': _shared(m, ram_gb, 'loras').name, 'strength_model': 1.0}},
        '7': {'class_type': 'LoadImage', 'inputs': {'image': names[0]}},
        '8': {'class_type': 'FluxKontextImageScale', 'inputs': {'image': ['7', 0]}},
        '9': {'class_type': 'TextEncodeQwenImageEditPlus', 'inputs': {
            'clip': ['2', 0], 'prompt': prompt, 'vae': ['3', 0], 'image1': ['8', 0]}},
        '10': {'class_type': 'TextEncodeQwenImageEditPlus', 'inputs': {
            'clip': ['2', 0], 'prompt': '', 'vae': ['3', 0], 'image1': ['8', 0]}},
    }
    for i, name in enumerate(names[1:], start=1):
        load, scale = str(30 + i * 2), str(31 + i * 2)
        g[load] = {'class_type': 'LoadImage', 'inputs': {'image': name}}
        g[scale] = {'class_type': 'FluxKontextImageScale', 'inputs': {'image': [load, 0]}}
        g['9']['inputs'][f'image{i + 1}'] = [scale, 0]
        g['10']['inputs'][f'image{i + 1}'] = [scale, 0]
    g.update({
        '11': {'class_type': 'FluxKontextMultiReferenceLatentMethod', 'inputs': {
            'conditioning': ['9', 0], 'reference_latents_method': 'index_timestep_zero'}},
        '12': {'class_type': 'FluxKontextMultiReferenceLatentMethod', 'inputs': {
            'conditioning': ['10', 0], 'reference_latents_method': 'index_timestep_zero'}},
        '13': {'class_type': 'VAEEncode', 'inputs': {'pixels': ['8', 0], 'vae': ['3', 0]}},
        '14': {'class_type': 'KSampler', 'inputs': {
            'model': ['4', 0], 'seed': int(seed), 'steps': m.steps, 'cfg': 1.0,
            'sampler_name': 'euler', 'scheduler': 'simple', 'positive': ['11', 0],
            'negative': ['12', 0], 'latent_image': ['13', 0], 'denoise': 1.0}},
        '15': {'class_type': 'VAEDecode', 'inputs': {'samples': ['14', 0], 'vae': ['3', 0]}},
        '16': {'class_type': 'SaveImage', 'inputs': {'images': ['15', 0], 'filename_prefix': prefix}},
    })
    return g


def _flux2(model, variant, prompt, seed, width, height, image_name, ram_gb, prefix, images=None,
           remix=None):
    """FLUX.2 [klein] (CFGGuider, cfg 1) and FLUX.2 [dev] (FluxGuidance + turbo LoRA).
    HENRY II (OpenLab): an edit sees up to three pictures (one ReferenceLatent each); `remix`
    (0.05-1, how much to redraw) starts from the first picture instead of empty noise."""
    dev = model is FLUX2_DEV
    names = _names(image_name, images)
    image_name = names[0] if names else None
    g = {
        '1': _model_loader(variant),
        '2': {'class_type': 'CLIPLoader', 'inputs': {
            'clip_name': _shared(model, ram_gb, 'text_encoders').name, 'type': 'flux2',
            'device': 'default'}},
        '3': {'class_type': 'VAELoader', 'inputs': {'vae_name': _shared(model, ram_gb, 'vae').name}},
        '4': {'class_type': 'CLIPTextEncode', 'inputs': {'clip': ['2', 0], 'text': prompt}},
        '20': {'class_type': 'RandomNoise', 'inputs': {'noise_seed': int(seed)}},
        '21': {'class_type': 'KSamplerSelect', 'inputs': {'sampler_name': 'euler'}},
    }
    model_ref = ['1', 0]
    if dev:
        g['5'] = {'class_type': 'LoraLoaderModelOnly', 'inputs': {
            'model': ['1', 0], 'lora_name': _shared(model, ram_gb, 'loras').name,
            'strength_model': 1.0}}
        model_ref = ['5', 0]
        g['6'] = {'class_type': 'FluxGuidance', 'inputs': {'conditioning': ['4', 0], 'guidance': 4.0}}
        positive = ['6', 0]
    else:
        g['6'] = {'class_type': 'ConditioningZeroOut', 'inputs': {'conditioning': ['4', 0]}}
        positive, negative = ['4', 0], ['6', 0]
    if image_name:
        g['10'] = {'class_type': 'LoadImage', 'inputs': {'image': image_name}}
        g['11'] = {'class_type': 'ImageScaleToTotalPixels', 'inputs': {
            'image': ['10', 0], 'upscale_method': 'area' if dev else 'nearest-exact',
            'megapixels': 1.0, 'resolution_steps': 1}}
        g['12'] = {'class_type': 'GetImageSize', 'inputs': {'image': ['11', 0]}}
        g['13'] = {'class_type': 'VAEEncode', 'inputs': {'pixels': ['11', 0], 'vae': ['3', 0]}}
        encoded = [['13', 0]]
        if remix is None:
            for i, name in enumerate(names[1:], start=1):
                n = 40 + i * 10
                g[str(n)] = {'class_type': 'LoadImage', 'inputs': {'image': name}}
                g[str(n + 1)] = {'class_type': 'ImageScaleToTotalPixels', 'inputs': {
                    'image': [str(n), 0], 'upscale_method': 'area' if dev else 'nearest-exact',
                    'megapixels': 1.0, 'resolution_steps': 1}}
                g[str(n + 3)] = {'class_type': 'VAEEncode', 'inputs': {'pixels': [str(n + 1), 0],
                                                                      'vae': ['3', 0]}}
                encoded.append([str(n + 3), 0])
            for i, latent in enumerate(encoded):
                pos, neg = ('14', '15') if i == 0 else (str(44 + i * 10), str(45 + i * 10))
                g[pos] = {'class_type': 'ReferenceLatent', 'inputs': {'conditioning': positive,
                                                                     'latent': latent}}
                positive = [pos, 0]
                if not dev:
                    g[neg] = {'class_type': 'ReferenceLatent', 'inputs': {'conditioning': negative,
                                                                         'latent': latent}}
                    negative = [neg, 0]
        w, h = ['12', 0], ['12', 1]
    else:
        w, h = int(width), int(height)
    g['22'] = {'class_type': 'Flux2Scheduler', 'inputs': {'steps': model.steps, 'width': w, 'height': h}}
    sigmas, latent_image = ['22', 0], ['23', 0]
    if remix is not None and image_name:
        g['28'] = {'class_type': 'SplitSigmasDenoise', 'inputs': {
            'sigmas': ['22', 0], 'denoise': min(1., max(.05, float(remix)))}}
        sigmas, latent_image = ['28', 1], ['13', 0]
    else:
        g['23'] = {'class_type': 'EmptyFlux2LatentImage', 'inputs': {'width': w, 'height': h,
                                                                     'batch_size': 1}}
    if dev:
        g['24'] = {'class_type': 'BasicGuider', 'inputs': {'model': model_ref, 'conditioning': positive}}
    else:
        g['24'] = {'class_type': 'CFGGuider', 'inputs': {'model': model_ref, 'positive': positive,
                                                         'negative': negative, 'cfg': 1.0}}
    g['25'] = {'class_type': 'SamplerCustomAdvanced', 'inputs': {
        'noise': ['20', 0], 'guider': ['24', 0], 'sampler': ['21', 0], 'sigmas': sigmas,
        'latent_image': latent_image}}
    g['26'] = {'class_type': 'VAEDecode', 'inputs': {'samples': ['25', 0], 'vae': ['3', 0]}}
    g['27'] = {'class_type': 'SaveImage', 'inputs': {'images': ['26', 0], 'filename_prefix': prefix}}
    return g


def _ksampler(model, variant, prompt, seed, width, height, image_name, ram_gb, prefix, remix):
    """HENRY II (OpenLab): Z-Image Turbo and Qwen-Image 2512, create or remix."""
    z = model is Z_IMAGE
    g = {
        '1': _model_loader(variant),
        '2': {'class_type': 'CLIPLoader', 'inputs': {
            'clip_name': _shared(model, ram_gb, 'text_encoders').name,
            'type': 'lumina2' if z else 'qwen_image', 'device': 'default'}},
        '3': {'class_type': 'VAELoader', 'inputs': {'vae_name': _shared(model, ram_gb, 'vae').name}},
        '5': {'class_type': 'ModelSamplingAuraFlow', 'inputs': {'model': ['1', 0], 'shift': 3.0 if z else 3.1}},
        '8': {'class_type': 'CLIPTextEncode', 'inputs': {'clip': ['2', 0], 'text': prompt}},
    }
    model_ref = ['5', 0]
    if z:
        g['9'] = {'class_type': 'ConditioningZeroOut', 'inputs': {'conditioning': ['8', 0]}}
    else:
        g['7'] = {'class_type': 'LoraLoaderModelOnly', 'inputs': {
            'model': ['5', 0], 'lora_name': _shared(model, ram_gb, 'loras').name, 'strength_model': 1.0}}
        model_ref = ['7', 0]
        g['9'] = {'class_type': 'CLIPTextEncode', 'inputs': {'clip': ['2', 0], 'text': ''}}
    if remix is not None:
        g['40'] = {'class_type': 'LoadImage', 'inputs': {'image': image_name}}
        g['41'] = {'class_type': 'ImageScaleToTotalPixels', 'inputs': {
            'image': ['40', 0], 'upscale_method': 'area', 'megapixels': 1.0, 'resolution_steps': 1}}
        g['42'] = {'class_type': 'VAEEncode', 'inputs': {'pixels': ['41', 0], 'vae': ['3', 0]}}
        latent, denoise = ['42', 0], min(1., max(.05, float(remix)))
    else:
        g['10'] = {'class_type': 'EmptySD3LatentImage', 'inputs': {
            'width': int(width), 'height': int(height), 'batch_size': 1}}
        latent, denoise = ['10', 0], 1.0
    g['11'] = {'class_type': 'KSampler', 'inputs': {
        'model': model_ref, 'seed': int(seed), 'steps': model.steps, 'cfg': 1.0,
        'sampler_name': 'res_multistep' if z else 'euler', 'scheduler': 'simple',
        'positive': ['8', 0], 'negative': ['9', 0], 'latent_image': latent, 'denoise': denoise}}
    g['12'] = {'class_type': 'VAEDecode', 'inputs': {'samples': ['11', 0], 'vae': ['3', 0]}}
    g['13'] = {'class_type': 'SaveImage', 'inputs': {'images': ['12', 0], 'filename_prefix': prefix}}
    return g


def build(model, variant, prompt, seed, image_name=None, width=1344, height=768, ram_gb=None,
          prefix='StrokeScribe', images=None, remix=None):
    """Workflow for a task: with image_name (or up to three `images`) it edits them, otherwise
    it creates one. remix (0.05-1): redraw the first image by that much."""
    names = _names(image_name, images)
    if remix is not None and not names:
        raise ValueError('Remix needs an image: add one first.')
    if model is QWEN_EDIT:
        if not names:
            raise ValueError('Qwen-Image-Edit edits an image: choose an image first.')
        if remix is not None:
            raise ValueError('Qwen-Image-Edit cannot remix: choose another model.')
        return qwen_edit(variant, image_name, prompt, seed, ram_gb, prefix, images=images)
    # The models need sizes divisible by 16 (1080 is not): draw a little bigger, then trim (OpenLab).
    w, h = -(-int(width) // 16) * 16, -(-int(height) // 16) * 16
    if model in (FLUX2_KLEIN, FLUX2_DEV):
        g = _flux2(model, variant, prompt, seed, w, h, image_name, ram_gb, prefix, images=images, remix=remix)
    elif model in (Z_IMAGE, QWEN_IMAGE):
        if names and remix is None:
            raise ValueError(f'{model.name} cannot edit: choose another model.')
        g = _ksampler(model, variant, prompt, seed, w, h, names[0] if names else None, ram_gb, prefix, remix)
    else:
        raise ValueError('Unknown model')
    if not names and (w, h) != (int(width), int(height)):
        out = next(n for n in g.values() if n['class_type'] == 'SaveImage')
        g['89'] = {'class_type': 'ImageScale', 'inputs': {
            'image': out['inputs']['images'], 'upscale_method': 'lanczos', 'width': int(width),
            'height': int(height), 'crop': 'center'}}
        out['inputs']['images'] = ['89', 0]
    return g


SIZES = {  # width, height (OpenLab's list)
    'Wide 16:9': (1344, 768), 'Landscape 4:3': (1152, 864), 'Square 1:1': (1024, 1024),
    'Portrait 3:4': (864, 1152), 'Tall 9:16': (768, 1344), 'Thumbnail (YouTube)': (1280, 720),
    'Landscape Full HD': (1920, 1080), 'Vertical post 4:5': (1080, 1350), 'Large square': (1536, 1536),
    'Large wide 16:9': (2048, 1152), 'Large tall 9:16': (1152, 2048),
}
