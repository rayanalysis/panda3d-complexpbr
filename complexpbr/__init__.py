import os, time, sys
from pathlib import Path
from panda3d.core import Shader, ShaderAttrib, TextureStage, TexGenAttrib, NodePath
from panda3d.core import Texture, ATS_none, Vec3, Vec4, AuxBitplaneAttrib, PNMImage, AntialiasAttrib
from panda3d.core import load_prc_file_data
from direct.stdpy import threading2
from direct.filter.FilterManager import FilterManager
from panda3d.core import PointLight, Spotlight, AmbientLight, PerspectiveLens
from importlib import resources 
from importlib.resources import files


complexpbr_init = True

def set_cubebuff_inactive():
    def set_thread():
        time.sleep(.5)
        base.cube_buffer.set_active(0)
    return threading2._start_new_thread(set_thread,())

def set_cubebuff_active():
    def set_thread():
        time.sleep(.5)
        base.cube_buffer.set_active(1)
    return threading2._start_new_thread(set_thread,())

def rotate_cubemap(task):
    base.complexpbr_map.set_h(base.render,base.cam.get_h(base.render))
    base.complexpbr_map.set_p(base.render,base.cam.get_p(base.render) + 90)
    cam_pos = base.cam.get_pos(base.render)
    if base.env_cam_pos is not None:
        base.complexpbr_map.set_pos(base.env_cam_pos[0],base.env_cam_pos[1],base.env_cam_pos[2]+base.complexpbr_map_z)
    else:
        base.complexpbr_map.set_pos(cam_pos[0],cam_pos[1],cam_pos[2]+base.complexpbr_map_z)
        
    if base.complexpbr_z_tracking:
        cam_relative_pos = base.cam.get_pos(base.render)
        cam_relative_pos[2] = cam_relative_pos[2]-(2 * cam_relative_pos[2])
        base.env_cam_pos = cam_relative_pos

    base.cam_pos = cam_pos
    
    return task.cont

def smooth_ssao(ssao_samples=64,ssao_radius=0.4,ssao_bias=0.05,ssao_intensity=0.5,ssao_step_time=0.1):
    if base.complexpbr_screenspace_init:
        base.ssao_samples_half = int(ssao_samples/2)
        base.ssao_current_samples = base.ssao_samples_half
        base.ssao_down_bool = True
        base.ssao_bias = ssao_bias
        base.ssao_current_bias = base.ssao_bias
        base.ssao_step_time = ssao_step_time
        base.ssao_intensity = ssao_intensity
        base.ssao_radius = ssao_radius
        
        base.screen_quad.set_shader_input('ssao_intensity', base.ssao_intensity)
        base.screen_quad.set_shader_input("ssao_radius", base.ssao_radius)
        
        def smooth_task(task):
            if base.ssao_down_bool and base.ssao_current_samples < ssao_samples:
                base.ssao_current_samples += 1
                base.screen_quad.set_shader_input('ssao_samples', base.ssao_current_samples)
                base.screen_quad.set_shader_input('ssao_bias', base.ssao_current_bias)
                
            else:
                base.ssao_current_samples -= 1
                base.screen_quad.set_shader_input('ssao_samples', base.ssao_current_samples)
                base.screen_quad.set_shader_input('ssao_bias', base.ssao_current_bias)
                base.ssao_down_bool = False
                
            if base.ssao_current_samples < base.ssao_samples_half:
                base.ssao_down_bool = True
            
            task.delay_time = base.ssao_step_time
            return task.again
        
        base.task_mgr.add(smooth_task, 'smooth_ssao_task')
    else:
        print('smooth_ssao failed to start up, did you call screenspace_init() yet?')
    
def remove_smooth_ssao():
    if base.complexpbr_screenspace_init:
        try:
            def ssao_stop(task):
                base.task_mgr.remove('smooth_ssao_task')
                
            base.task_mgr.add(ssao_stop, 'ssao_stop')

            ssao_samples = 0
            ssao_radius = 0.0
            ssao_bias = 0.0
            ssao_intensity = 0.0
            
            base.screen_quad.set_shader_input('ssao_samples', ssao_samples)
            base.screen_quad.set_shader_input('ssao_radius', ssao_radius)
            base.screen_quad.set_shader_input('ssao_bias', ssao_bias)
            base.screen_quad.set_shader_input('ssao_intensity', ssao_intensity)
            
        except:
            print('smooth_ssao_task not found.')
    else:
        print('remove_smooth_ssao failed to start up, did you call screenspace_init() yet?')

def screenspace_init(dist=False):
    auxbits = 0
    auxbits |= AuxBitplaneAttrib.ABOAuxNormal

    filter_manager = FilterManager(base.win, base.cam)
    scene_tex = Texture("scene_tex")
    depth_tex = Texture("depth_tex")
    normal_tex = Texture("normal_tex")
    all_tex = {}
    # prevent edge artifacts when rendering the screen_quad scene_tex
    scene_tex.set_wrap_u(Texture.WM_clamp)
    scene_tex.set_wrap_v(Texture.WM_clamp)
    
    screen_quad = filter_manager.render_scene_into(colortex=scene_tex,
                                                   auxbits=auxbits,
                                                   # depthtex=depth_tex,
                                                   auxtex=normal_tex,
                                                   textures=all_tex)
    
    Texture.set_textures_power_2(ATS_none)
    window_size = [base.win.get_x_size(),base.win.get_y_size()]
    camera_near = base.camLens.get_near()
    camera_far = base.camLens.get_far()
    
    bloom_intensity = 0.0  # default Bloom to 0.0 / off
    bloom_blur_width = 10
    bloom_samples = 6
    bloom_threshold = 0.7
    ssr_intensity = 0.5
    ssr_step = 4.0
    ssr_fresnel_pow = 3.0
    ssr_samples = 0  # default SSR to 0.0 / off
    screen_ray_factor = 0.1
    ssr_depth_cutoff = 0.6
    ssr_depth_min = 0.5
    ssao_samples = 0
    ssao_radius = 0
    ssao_bias = 0
    ssao_intensity = 0
    reflection_threshold = 0.1
    hsv_r = 1.0
    hsv_g = 1.0
    hsv_b = 1.0
    final_brightness = 1.0

    if dist:
        vert = Path('min_v.vert')
        frag = Path('min_f.frag')

    else:
        shader_dir = files('complexpbr')
        # shader_dir = os.getcwd()
        vert = (shader_dir / 'min_v.vert')
        frag = (shader_dir / 'min_f.frag')
        
    shader = Shader.load(Shader.SL_GLSL, vert, frag)
    screen_quad.set_shader(shader)
    screen_quad.set_shader_input("window_size", window_size)
    screen_quad.set_shader_input("scene_tex", scene_tex)
    screen_quad.set_shader_input("depth_tex", depth_tex)
    screen_quad.set_shader_input("normal_tex", normal_tex)
    screen_quad.set_shader_input("cameraNear", camera_near)
    screen_quad.set_shader_input("cameraFar", camera_far)
    screen_quad.set_shader_input("bloom_intensity", bloom_intensity)
    screen_quad.set_shader_input("bloom_threshold", bloom_threshold)
    screen_quad.set_shader_input("bloom_blur_width", bloom_blur_width)
    screen_quad.set_shader_input("bloom_samples", bloom_samples)
    screen_quad.set_shader_input("ssr_intensity", ssr_intensity)
    screen_quad.set_shader_input("ssr_step", ssr_step)
    screen_quad.set_shader_input("ssr_fresnel_pow", ssr_fresnel_pow)
    screen_quad.set_shader_input("ssr_samples", ssr_samples)
    screen_quad.set_shader_input("screen_ray_factor", screen_ray_factor)
    screen_quad.set_shader_input("ssr_depth_cutoff", ssr_depth_cutoff)
    screen_quad.set_shader_input("ssr_depth_min", ssr_depth_min)
    screen_quad.set_shader_input("ssao_samples", ssao_samples)
    screen_quad.set_shader_input("ssao_radius", ssao_radius)
    screen_quad.set_shader_input("ssao_bias", ssao_bias)
    screen_quad.set_shader_input("ssao_intensity", ssao_intensity)
    screen_quad.set_shader_input("reflection_threshold", reflection_threshold)
    screen_quad.set_shader_input("hsv_r", hsv_r)
    screen_quad.set_shader_input("hsv_g", hsv_g)  # HSV saturation adjustment
    screen_quad.set_shader_input("hsv_b", hsv_b)
    screen_quad.set_shader_input("final_brightness", final_brightness)
    
    base.screen_quad = screen_quad
    base.render.set_antialias(AntialiasAttrib.MMultisample)
    base.complexpbr_screenspace_init = True

def complexpbr_rig_init(node, intensity, lut_fill, shadow_boost, soft_shadow_samples):
    load_prc_file_data('', 'hardware-animated-vertices #t')
    load_prc_file_data('', 'framebuffer-srgb #t')
    load_prc_file_data('', 'framebuffer-depth-32 1')
    load_prc_file_data('', 'gl-depth-zero-to-one #f')
    load_prc_file_data('', 'gl-cube-map-seamless 1')
    load_prc_file_data('', 'framebuffer-multisample 1')
    load_prc_file_data('', 'multisamples 4')
    
    brdf_lut_tex = Texture("complexpbr_lut")
    brdf_lut_image = PNMImage()
    brdf_lut_image.clear(x_size=base.win.get_x_size(),y_size=base.win.get_y_size(),num_channels=4)
    brdf_lut_image.fill(red=lut_fill[0],green=lut_fill[1],blue=lut_fill[2])
    # brdf_lut_image.alpha_fill(1.0)
    brdf_lut_tex.load(brdf_lut_image)
    brdf_lut_ext_tex = Path('output_brdf_lut.png')
    
    if brdf_lut_ext_tex.is_file():
        brdf_lut_tex = loader.load_texture('output_brdf_lut.png')
    else:
        brdf_lut_tex.load(brdf_lut_image)

    displacement_scale_val = 0.0  # default to 0 to avoid having to check for displacement
    displacement_map = Texture()
    specular_factor = 1.0
    soft_shadow_inverse_radius = 500

    node.set_shader(base.complexpbr_shader)

    node.set_tex_gen(TextureStage.get_default(), TexGenAttrib.MWorldCubeMap)
    node.set_shader_input("cubemaptex", base.cube_buffer.get_texture())
    node.set_shader_input("brdfLUT", brdf_lut_tex)
    node.set_shader_input("ao", intensity)
    node.set_shader_input("shadow_boost", shadow_boost)
    node.set_shader_input("displacement_scale", displacement_scale_val)
    node.set_shader_input("displacement_map", displacement_map)
    node.set_shader_input("specular_factor", specular_factor)
    node.set_shader_input("soft_shadow_samples", soft_shadow_samples)
    node.set_shader_input("soft_shadow_inverse_radius", soft_shadow_inverse_radius)

    base.task_mgr.add(rotate_cubemap)

    base.complexpbr_skin_attrib = ShaderAttrib.make(base.complexpbr_shader)
    base.complexpbr_skin_attrib = base.complexpbr_skin_attrib.set_flag(ShaderAttrib.F_hardware_skinning, True)

def skin(node):
    node.set_attrib(base.complexpbr_skin_attrib)
    
def copy_to_dist():
    shader_dir = files('complexpbr')
    # shader_dir = os.getcwd()
    r_vert = (shader_dir / 'ibl_v.vert').read_text()
    r_frag = (shader_dir / 'ibl_f.frag').read_text()
    s_vert = (shader_dir / 'min_v.vert').read_text()
    s_frag = (shader_dir / 'min_f.frag').read_text()
    
    (Path('ibl_v.vert')).write_text(r_vert)
    (Path('ibl_f.frag')).write_text(r_frag)
    (Path('min_v.vert')).write_text(s_vert)
    (Path('min_f.frag')).write_text(s_frag)
            
def apply_shader(node=None,intensity=1.0,env_cam_pos=None,env_res=1024,lut_fill=[1.0,0.0,0.0],complexpbr_z_tracking=False,
custom_dir='',default_lighting=False,shadow_boost=0.3,soft_shadow_samples=0,cubebuff=True,dist=False):
    global complexpbr_init
    
    base.complexpbr_custom_dir = custom_dir

    if complexpbr_init:
        complexpbr_init = False
        
        if dist:
            vert = Path('ibl_v.vert')
            frag = Path('ibl_f.frag')

        else:
            shader_dir = files('complexpbr')
            # shader_dir = os.getcwd()
            vert = (shader_dir / 'ibl_v.vert')
            frag = (shader_dir / 'ibl_f.frag')
        
        base.complexpbr_shader = Shader.load(Shader.SL_GLSL, vert, frag)

        base.complexpbr_map = NodePath('cuberig')
        base.cube_buffer = base.win.make_cube_map('cubemap', env_res, base.complexpbr_map)
        base.complexpbr_map.reparent_to(base.render)
        base.complexpbr_map_z = 0
        base.env_cam_pos = env_cam_pos
        base.complexpbr_z_tracking = complexpbr_z_tracking
        base.complexpbr_append_shader_count = 0

    complexpbr_rig_init(node, intensity=intensity, lut_fill=lut_fill, shadow_boost=shadow_boost, soft_shadow_samples=soft_shadow_samples)
    
    if default_lighting:
        try:
            complexpbr_default_lighting()
        except:
            print('complexpbr message: Default lighting setup failed.')
    # Modification to make rendering "work" more of the time in a lot of scenarios where the model is black.
    if cubebuff:
        set_cubebuff_active()
    
    
def append_shader(node=None,frag_body_mod='',frag_main_mod='',vert_body_mod='',vert_main_mod='',intensity=1.0,env_cam_pos=None,
env_res=256,lut_fill=[1.0,0.0,0.0],complexpbr_z_tracking=False,shadow_boost=0.0):

    vert = base.complexpbr_custom_dir + "ibl_v.vert"
    frag = base.complexpbr_custom_dir + "ibl_f.frag"

    extant_append_shaders = []
    if base.complexpbr_custom_dir == '':
        local_shader_dir = os.listdir()
    else:
        local_shader_dir = os.listdir(base.complexpbr_custom_dir)

    for item in local_shader_dir:
        if 'ibl_f_' in item:
            item = item.strip('ibl_f_').strip('.frag')
            extant_append_shaders.append(int(item))

    extant_append_shaders = sorted(extant_append_shaders)
    
    try:
        top_extant_shader_val = extant_append_shaders.pop()
        base.complexpbr_append_shader_count = top_extant_shader_val + 1
    except:
        base.complexpbr_append_shader_count = 1

    append_shader_file = ''
    input_body_reached = False
    main_reached = False
    end_reached = False
    
    input_frag_body_mod = frag_body_mod
    input_frag_main_mod = frag_main_mod
    
    input_vert_body_mod = vert_body_mod
    input_vert_main_mod = vert_main_mod
    
    # fragment modification begins
    if input_frag_body_mod != '' or input_frag_main_mod != '':
        with open(frag) as shaderfile:
            shaderstr = shaderfile.read()
            for line in shaderstr.split('\n'):
                append_shader_file += (line + '\n')
                if 'uniform float shadow_boost' in line:
                    break
                    
            append_shader_file += (input_frag_body_mod + '\n')
            # print(append_shader_file)
            
            for line in shaderstr.split('\n'):
                if 'const float LIGHT_CUTOFF' in line:
                    # print(line)
                    # print('input body reached')
                    input_body_reached = True
                    
                if 'void main' in line:
                    main_reached = True
                                       
                if input_body_reached and not main_reached:
                    append_shader_file += (line + '\n')
                    
            main_reached = False
                    
            for line in shaderstr.split('\n'):
                if 'void main' in line:
                    main_reached = True
                    
                if 'outputNormal = texture(p3d_Texture2, v_texcoord).rgb * 0.5 + vec3(0.5);' in line:
                    end_reached = True
                    # print(line)
                    # print('end reached')
                    
                if main_reached and not end_reached:
                    append_shader_file += (line + '\n')
                    
            append_shader_file += (input_frag_main_mod + '\n')
            
            end_reached = False
            
            for line in shaderstr.split('\n'):
                if 'outputNormal = texture(p3d_Texture2, v_texcoord).rgb * 0.5 + vec3(0.5);' in line:
                    end_reached = True
                    # print('end reached')
                    
                if end_reached:
                    append_shader_file += (line + '\n')
                        
            out_v = open(base.complexpbr_custom_dir + 'ibl_f_' + str(base.complexpbr_append_shader_count) + '.frag', 'w')
            
            for line in append_shader_file.split('\n'):
                out_v.write(line)
                out_v.write('\n')
                
            out_v.close()
                
            frag = base.complexpbr_custom_dir + 'ibl_f_' + str(base.complexpbr_append_shader_count) + '.frag'
    
    # vertex modification begins
    append_shader_file = ''
    input_body_reached = False
    main_reached = False
    end_reached = False
    
    if input_vert_body_mod != '' or input_vert_main_mod != '':
        extant_append_shaders = []

        for item in local_shader_dir:
            if 'ibl_v_' in item:
                item = item.strip('ibl_v_').strip('.vert')
                extant_append_shaders.append(int(item))

        extant_append_shaders = sorted(extant_append_shaders)
        
        try:
            top_extant_shader_val = extant_append_shaders.pop()
            base.complexpbr_append_shader_count = top_extant_shader_val + 1
        except:
            base.complexpbr_append_shader_count = 1
            
        with open(vert) as shaderfile:
            shaderstr = shaderfile.read()
            for line in shaderstr.split('\n'):
                append_shader_file += (line + '\n')
                if 'uniform float displacement_scale;' in line:
                    break
                    
            append_shader_file += (input_vert_body_mod + '\n')
            # print(append_shader_file)
            
            for line in shaderstr.split('\n'):
                if 'uniform struct p3d_LightSourceParameters {' in line:
                    # print(line)
                    # print('input body reached')
                    input_body_reached = True
                    
                if 'void main' in line:
                    main_reached = True
                                       
                if input_body_reached and not main_reached:
                    append_shader_file += (line + '\n')
                    
            main_reached = False
                    
            for line in shaderstr.split('\n'):
                if 'void main' in line:
                    main_reached = True
                    
                if 'gl_Position = p3d_ProjectionMatrix * model_view_displaced_vertex;' in line:
                    end_reached = True
                    # print(line)
                    # print('end reached')
                    
                if main_reached and not end_reached:
                    append_shader_file += (line + '\n')
                    
            append_shader_file += (input_vert_main_mod + '\n')
            
            end_reached = False
            
            for line in shaderstr.split('\n'):
                if 'gl_Position = p3d_ProjectionMatrix * model_view_displaced_vertex;' in line:
                    end_reached = True
                    # print('end reached')
                    
                if end_reached:
                    append_shader_file += (line + '\n')
                        
            out_v = open(base.complexpbr_custom_dir + 'ibl_v_' + str(base.complexpbr_append_shader_count) + '.vert', 'w')
            
            for line in append_shader_file.split('\n'):
                out_v.write(line)
                out_v.write('\n')
                
            out_v.close()
                
            vert = base.complexpbr_custom_dir + 'ibl_v_' + str(base.complexpbr_append_shader_count) + '.vert'

    append_shader = Shader.load(Shader.SL_GLSL, vert, frag)
    node.set_shader(append_shader)

def create_locate_base_dir():
    if base.complexpbr_custom_dir == '':
        local_shader_dir = os.listdir()
    else:
        local_shader_dir = os.listdir(base.complexpbr_custom_dir)

    return local_shader_dir

def remove_shader_files():
    local_shader_dir = create_locate_base_dir()
    shader_file_strings = ['ibl_f', 'ibl_v', 'min_f', 'min_v']

    for item in local_shader_dir:
        for fs in shader_file_strings:
            if fs in item:
                os.remove(base.complexpbr_custom_dir + item)

def remove_ibl_files():
    local_shader_dir = create_locate_base_dir()
    shader_file_strings = ['ibl_f', 'ibl_v']

    for item in local_shader_dir:
        for fs in shader_file_strings:
            if fs in item:
                os.remove(base.complexpbr_custom_dir + item)

def remove_ss_files():
    local_shader_dir = create_locate_base_dir()
    shader_file_strings = ['min_f', 'min_v']

    for item in local_shader_dir:
        for fs in shader_file_strings:
            if fs in item:
                os.remove(base.complexpbr_custom_dir + item)

def complexpbr_default_lighting():
    amb_light = AmbientLight('amb_light')
    amb_light.set_color(Vec4(Vec3(1),1))
    amb_light_node = base.render.attach_new_node(amb_light)
    base.render.set_light(amb_light_node)

    slight_1 = Spotlight('slight_1')
    slight_1.set_color(Vec4(Vec3(5),1))
    slight_1.set_shadow_caster(True, 8192, 8192)
    # slight_1.set_attenuation((0.5,0,0.000005))
    lens = PerspectiveLens()
    slight_1.set_lens(lens)
    slight_1.get_lens().set_fov(120)
    slight_1_node = base.render.attach_new_node(slight_1)
    slight_1_node.set_pos(50, 50, 90)
    slight_1_node.look_at(0,0,0.5)
    base.render.set_light(slight_1_node)

    env_light_1 = PointLight('env_light_1')
    env_light_1.set_color(Vec4(Vec3(1),1))
    env_light_1 = base.render.attach_new_node(env_light_1)
    env_light_1.set_pos(0,0,-1)

class Shaders:
    def __init__(self):
        return
